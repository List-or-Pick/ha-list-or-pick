"""Sensors."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, override

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import ListOrPickConfigEntry, ListOrPickCoordinator
from .entity import AccountEntity, PickEntity, async_add_pick_entities
from .pylistorpick import Pick
from .pylistorpick.models import ACTIVE, COMPLETED, TIE_PENDING
from .util import picked_by, shown_name
from .voters import household

PARALLEL_UPDATES = 0

PHASES = {ACTIVE: "voting", TIE_PENDING: "tie", COMPLETED: "decided"}


@dataclass(frozen=True, kw_only=True)
class AccountSensorDescription(SensorEntityDescription):
    """Describes a sensor about the account."""

    value: Callable[[ListOrPickCoordinator], str | int | None]
    attributes: Callable[[ListOrPickCoordinator], dict[str, Any]] | None = None


def _tonight(coordinator: ListOrPickCoordinator) -> dict[str, Any]:
    if (pick := coordinator.featured_pick) is None:
        return {
            "phase": "none",
            "config_entry_id": coordinator.config_entry.entry_id,
        }
    return {
        "phase": PHASES.get(pick.status, pick.status.lower()),
        "list_id": pick.id,
        "closes_at": pick.due_date,
        "winner": pick.winner.name if pick.winner else None,
        "share_url": pick.share_url,
        # The card asks for the details when one of these changes
        "total_votes": sum(each.votes.total for each in coordinator.picks.values()),
        "open_picks": sum(each.is_open for each in coordinator.picks.values()),
        "config_entry_id": coordinator.config_entry.entry_id,
    }


def _limits(coordinator: ListOrPickCoordinator) -> dict[str, Any]:
    account = coordinator.data.account
    return {
        "unlimited": account.monthly_limit is None,
        "monthly_limit": account.monthly_limit,
        "used": account.used,
        "tier": account.tier,
        "resets_at": account.resets_at,
    }


ACCOUNT_SENSORS = (
    AccountSensorDescription(
        key="tonight",
        translation_key="tonight",
        value=lambda coordinator: (
            pick.title[:255] if (pick := coordinator.featured_pick) else None
        ),
        attributes=_tonight,
    ),
    AccountSensorDescription(
        key="lists_left",
        translation_key="lists_left",
        value=lambda coordinator: coordinator.data.account.remaining,
        attributes=_limits,
    ),
    AccountSensorDescription(
        key="open_picks",
        translation_key="open_picks",
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda coordinator: sum(
            pick.is_open for pick in coordinator.picks.values()
        ),
    ),
    AccountSensorDescription(
        key="unread_notifications",
        translation_key="unread_notifications",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value=lambda coordinator: coordinator.data.account.unread_notifications,
    ),
)


@dataclass(frozen=True, kw_only=True)
class PickSensorDescription(SensorEntityDescription):
    """Describes a sensor about a pick."""

    value: Callable[[Pick], str | int | datetime | None]
    attributes: Callable[[Pick], dict[str, Any]] | None = None


PICK_SENSORS = (
    PickSensorDescription(
        key="status",
        translation_key="status",
        device_class=SensorDeviceClass.ENUM,
        options=[ACTIVE.lower(), TIE_PENDING.lower(), COMPLETED.lower()],
        value=lambda pick: pick.status.lower() if pick.status in PHASES else None,
        attributes=lambda pick: {
            "status_raw": pick.status,
            "picker_mode": pick.picker_mode,
            "list_type": pick.type,
            "my_role": pick.my_role,
        },
    ),
    PickSensorDescription(
        key="winner",
        translation_key="winner",
        value=lambda pick: pick.winner.name[:255] if pick.winner else None,
        attributes=lambda pick: {
            "option_id": pick.selected_option_id,
            "picked_by": picked_by(pick),
            "decided_at": pick.completed_at,
        },
    ),
    PickSensorDescription(
        key="closes_at",
        translation_key="closes_at",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda pick: pick.due_date if pick.is_open else None,
    ),
)

VOTES = SensorEntityDescription(
    key="votes", translation_key="votes", state_class=SensorStateClass.MEASUREMENT
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ListOrPickConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        AccountSensor(coordinator, description) for description in ACCOUNT_SENSORS
    )
    async_add_pick_entities(
        entry,
        async_add_entities,
        lambda pick: [
            *(
                PickSensor(coordinator, pick, description)
                for description in PICK_SENSORS
            ),
            VotesSensor(coordinator, pick, VOTES),
        ],
    )


class AccountSensor(AccountEntity, SensorEntity):
    """A sensor about the account."""

    entity_description: AccountSensorDescription
    _unrecorded_attributes = frozenset(
        {"config_entry_id", "open_picks", "share_url", "total_votes"}
    )

    @property
    @override
    def native_value(self) -> str | int | None:
        return self.entity_description.value(self.coordinator)

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attributes is None:
            return None
        return self.entity_description.attributes(self.coordinator)


class PickSensor(PickEntity, SensorEntity):
    """A sensor about a pick."""

    entity_description: PickSensorDescription

    @property
    @override
    def native_value(self) -> str | int | datetime | None:
        return self.entity_description.value(self.pick)

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attributes is None:
            return None
        return self.entity_description.attributes(self.pick)


class VotesSensor(PickEntity, SensorEntity):
    """How many people voted, and who."""

    _unrecorded_attributes = frozenset(
        {"counts", "voters", "household_voted", "household_waiting"}
    )

    @property
    @override
    def native_value(self) -> int:
        return self.pick.votes.total

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        pick = self.pick
        votes = pick.votes
        voters = household(self.coordinator.config_entry)
        my_vote = pick.option(votes.my_vote)
        return {
            "my_vote": my_vote.name if my_vote else None,
            "counts": None
            if votes.counts is None
            else {
                option.name: votes.counts.get(option.id, 0) for option in pick.options
            },
            "voters": [
                name
                for voter in votes.voters
                if (name := shown_name(voter.display_name, self.voter_names))
            ],
            "household_voted": [
                voter.person for voter in voters if voter.has_voted(pick)
            ],
            "household_waiting": [
                voter.person for voter in voters if voter.can_vote(pick)
            ],
        }
