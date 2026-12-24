"""Fetches the account and its picks."""

from collections.abc import Callable
from datetime import datetime, timedelta
import itertools
import random
from typing import override

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .activity import Activity, ActivityTracker
from .const import (
    CONF_CLOSING_SOON_MINUTES,
    CONF_KEEP_HOURS,
    CONF_MIN_POLL_SECONDS,
    CONF_SERVER,
    CONF_SHOW,
    DEFAULT_CLOSING_SOON_MINUTES,
    DEFAULT_KEEP_HOURS,
    DOMAIN,
    LOGGER,
    MAX_POLL,
    MIN_POLL,
    SHOW_BOTH,
    SHOW_CREATED,
    WEBSITES,
)
from .pylistorpick import (
    OWNER,
    ListOrPickAuthError,
    ListOrPickClient,
    ListOrPickError,
    ListOrPickRateLimitError,
    Pick,
    Snapshot,
)
from .pylistorpick.models import GROUP, TIE_PENDING
from .util import share_url
from .voters import HouseholdVoter, household

type ListOrPickConfigEntry = ConfigEntry[ListOrPickCoordinator]

# Missing once can be the server catching up right after a pick was created
MISSES_BEFORE_REMOVAL = 2


class ListOrPickCoordinator(DataUpdateCoordinator[Snapshot]):
    """Keeps one account up to date and tells listeners what happened."""

    config_entry: ListOrPickConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ListOrPickConfigEntry,
        client: ListOrPickClient,
    ) -> None:
        """Set up the coordinator."""
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(minutes=1),
            always_update=False,
        )
        self.client = client
        self.picks: dict[str, Pick] = {}
        # Picks that have a device, with a number that changes when a pick comes back
        # after it was removed. A pick stays here through one missed look.
        self.known_picks: dict[str, int] = {}
        self._numbers = itertools.count()
        self.account_device_id: str | None = None
        self._misses: dict[str, int] = {}
        self._tracker = ActivityTracker()
        self._activity_listeners: list[Callable[[Activity], None]] = []

    @property
    def user_id(self) -> str:
        """Return the id of the connected account."""
        assert self.config_entry.unique_id
        return self.config_entry.unique_id

    @property
    def website(self) -> str:
        """Return the website that belongs to the server."""
        return WEBSITES[self.config_entry.data[CONF_SERVER]]

    def voter_url(self, pick: Pick, voter: HouseholdVoter, medium: str) -> str | None:
        """Return a link that votes as one person at home, so they can't vote twice.

        None when they can't vote, or can only do that by signing in.
        """
        if (
            pick.picker_mode != GROUP
            or not voter.can_vote(pick)
            or "voter_links" not in self.data.capabilities.features
        ):
            return None
        key = OWNER if voter.is_account_holder else voter.key
        token = self.client.voter_link_token(pick.id, key, voter.name)
        return f"{share_url(f'{self.website}/vote/{pick.id}', medium)}#{token}"

    @property
    def featured_pick(self) -> Pick | None:
        """Return the pick to show first.

        The open pick that closes soonest, otherwise the one decided last. A pick without
        a deadline that only someone else can decide may stay open for months, so it
        doesn't count.
        """
        distant = datetime.max.replace(tzinfo=dt_util.UTC)
        past = datetime.min.replace(tzinfo=dt_util.UTC)
        if open_picks := [
            pick
            for pick in self.picks.values()
            if pick.is_open
            and (
                pick.due_date
                or pick.can_vote
                or pick.picker_mode == GROUP
                or pick.status == TIE_PENDING
            )
        ]:
            return min(open_picks, key=lambda pick: pick.due_date or distant)
        return max(
            (pick for pick in self.picks.values() if not pick.is_open),
            key=lambda pick: pick.completed_at or past,
            default=None,
        )

    @override
    async def _async_update_data(self) -> Snapshot:
        options = self.config_entry.options
        try:
            snapshot = await self.client.snapshot(
                options.get(CONF_KEEP_HOURS, DEFAULT_KEEP_HOURS)
            )
        except ListOrPickAuthError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="auth_failed"
            ) from err
        except ListOrPickRateLimitError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="rate_limited",
                retry_after=err.retry_after or MAX_POLL.total_seconds() / 3,
            ) from err
        except ListOrPickError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"error": str(err)},
            ) from err

        seconds = max(
            snapshot.recommended_poll_seconds, options.get(CONF_MIN_POLL_SECONDS, 0)
        )
        seconds = min(max(seconds, MIN_POLL.total_seconds()), MAX_POLL.total_seconds())
        # Spread homes out, so they don't all ask at the same moment
        self.update_interval = timedelta(seconds=seconds * random.uniform(0.9, 1.1))

        show = options.get(CONF_SHOW, SHOW_BOTH)
        self.picks = {
            pick.id: pick
            for pick in snapshot.picks
            if show == SHOW_BOTH
            or (pick.my_role == "creator") == (show == SHOW_CREATED)
        }
        self._update_devices()
        activities = self._tracker.update(
            list(self.picks.values()),
            household(self.config_entry),
            timedelta(
                minutes=options.get(
                    CONF_CLOSING_SOON_MINUTES, DEFAULT_CLOSING_SOON_MINUTES
                )
            ),
            dt_util.utcnow(),
        )
        if activities:
            # Runs once the entities show the new data, so that an automation
            # started by an event never reads an old state
            self.hass.loop.call_soon(self._async_tell_activity, activities)
        return snapshot

    @callback
    def _async_tell_activity(self, activities: list[Activity]) -> None:
        for activity in activities:
            for listener in list(self._activity_listeners):
                listener(activity)

    @callback
    def _update_devices(self) -> None:
        """Track which picks have a device and remove the ones that are gone."""
        for pick_id in list(self.known_picks):
            if pick_id in self.picks:
                self._misses.pop(pick_id, None)
                continue
            self._misses[pick_id] = self._misses.get(pick_id, 0) + 1
            if self._misses[pick_id] >= MISSES_BEFORE_REMOVAL:
                del self._misses[pick_id]
                del self.known_picks[pick_id]
        for pick_id in self.picks:
            if pick_id not in self.known_picks:
                self.known_picks[pick_id] = next(self._numbers)
        self._remove_stale_devices()

    @callback
    def async_register_account_device(self) -> None:
        """Create the account's device, which every pick's device belongs to."""
        self.account_device_id = (
            dr.async_get(self.hass)
            .async_get_or_create(
                config_entry_id=self.config_entry.entry_id,
                identifiers={(DOMAIN, self.user_id)},
                name=self.config_entry.title,
                manufacturer="List or Pick",
                entry_type=dr.DeviceEntryType.SERVICE,
                configuration_url=f"{self.website}/my-lists",
            )
            .id
        )
        self._remove_stale_devices()

    @callback
    def async_listen_activity(
        self, listener: Callable[[Activity], None]
    ) -> CALLBACK_TYPE:
        """Call the listener for everything that happens."""
        self._activity_listeners.append(listener)
        return lambda: self._activity_listeners.remove(listener)

    @callback
    def _remove_stale_devices(self) -> None:
        registry = dr.async_get(self.hass)
        keep = {(DOMAIN, self.pick_identifier(pick_id)) for pick_id in self.known_picks}
        for device in dr.async_child_entries_for_config_entry(
            registry, self.config_entry.entry_id
        ):
            if not device.identifiers & keep:
                registry.async_remove_device(device.id)

    def pick_identifier(self, pick_id: str) -> str:
        """Return the id of a pick's device.

        Two accounts in one home can both see the same pick.
        """
        return f"{self.user_id}_{pick_id}"
