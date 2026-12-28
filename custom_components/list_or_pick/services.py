"""Actions."""

from datetime import datetime, timedelta
from typing import Any
from urllib.parse import urlparse

import probatio as vol

from homeassistant.components.person.const import DOMAIN as PERSON_DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError, Unauthorized
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.service import async_get_config_entry
from homeassistant.util import dt as dt_util
from homeassistant.util.json import JsonValueType

from .actions import async_run
from .const import DOMAIN, VOTE_ACTION_PREFIX
from .coordinator import ListOrPickConfigEntry, ListOrPickCoordinator
from .pylistorpick import Option, Pick
from .pylistorpick.models import GROUP, TIE_PENDING
from .util import picked_by, qr_image, share_url
from .voters import HouseholdVoter, household

ATTR_CLOSES_AT = "closes_at"
ATTR_CLOSES_IN = "closes_in"
ATTR_CONFIG_ENTRY_ID = "config_entry_id"
ATTR_DESCRIPTION = "description"
ATTR_INCLUDE_QR = "include_qr"
ATTR_LINK = "link"
ATTR_MODE = "mode"
ATTR_OPTION = "option"
ATTR_OPTIONS = "options"
ATTR_PICK = "pick"
ATTR_SHOW_VOTES = "show_votes"
ATTR_TITLE = "title"
ATTR_VOTE_ACTION = "vote_action"
ATTR_VOTER = "voter"

TONIGHT = "tonight"

type Fields = dict[vol.Marker, Any]

ENTRY: Fields = {vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string}
PICK: Fields = {**ENTRY, vol.Required(ATTR_PICK): cv.string}
NAME = vol.All(cv.string, vol.Strip, vol.Length(min=1))
CLOSES: Fields = {
    vol.Exclusive(ATTR_CLOSES_AT, "closes"): cv.datetime,
    vol.Exclusive(ATTR_CLOSES_IN, "closes"): cv.positive_time_period,
}

CREATE_PICK_SCHEMA = vol.Schema(
    {
        **ENTRY,
        **CLOSES,
        vol.Required(ATTR_TITLE): vol.All(NAME, vol.Length(max=200)),
        vol.Required(ATTR_OPTIONS): vol.All(cv.ensure_list, [NAME]),
        vol.Optional(ATTR_MODE, default="group"): vol.All(cv.string, vol.Lower),
        vol.Optional(ATTR_DESCRIPTION): vol.All(cv.string, vol.Length(max=1000)),
        vol.Optional(ATTR_SHOW_VOTES, default=False): cv.boolean,
    }
)
VOTE_SCHEMA = vol.Any(
    vol.Schema(
        {
            **PICK,
            vol.Required(ATTR_OPTION): NAME,
            vol.Optional(ATTR_VOTER): cv.entity_domain(PERSON_DOMAIN),
        }
    ),
    vol.Schema({vol.Required(ATTR_VOTE_ACTION): cv.string}),
)


def _invalid(key: str, **placeholders: str) -> ServiceValidationError:
    return ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key=key,
        translation_placeholders=placeholders,
    )


def _coordinator(call: ServiceCall) -> ListOrPickCoordinator:
    """Return the account that was chosen, or the only one there is."""
    entry: ListOrPickConfigEntry = async_get_config_entry(
        call.hass, DOMAIN, call.data.get(ATTR_CONFIG_ENTRY_ID)
    )
    return entry.runtime_data


def _coordinators(call: ServiceCall) -> list[ListOrPickCoordinator]:
    """Return the account that was chosen, or all of them."""
    if ATTR_CONFIG_ENTRY_ID in call.data:
        return [_coordinator(call)]
    return [
        entry.runtime_data
        for entry in call.hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED
    ]


def _find_pick(
    call: ServiceCall, reference: str | None = None
) -> tuple[ListOrPickCoordinator, Pick]:
    """Find a pick by its device, its id, its link or the word tonight."""
    reference = (reference or call.data[ATTR_PICK]).strip()
    if reference.lower() == TONIGHT:
        coordinator = _coordinator(call)
        if pick := coordinator.featured_pick:
            return coordinator, pick
        raise _invalid("no_pick")
    device = dr.async_get(call.hass).async_get(reference)
    if "/" in reference:
        reference = urlparse(reference).path.rstrip("/").rpartition("/")[2]
    for coordinator in _coordinators(call):
        for pick in coordinator.picks.values():
            identifier = (DOMAIN, coordinator.pick_identifier(pick.id))
            if pick.id == reference or (device and identifier in device.identifiers):
                return coordinator, pick
    raise _invalid("pick_not_found", pick=reference)


def _find_option(pick: Pick, reference: str) -> Option:
    """Find an option by its name, its id or its number."""
    for option in pick.options:
        if reference == option.id or reference.casefold() == option.name.casefold():
            return option
    if reference.isdecimal() and 0 < int(reference) <= len(pick.options):
        return pick.options[int(reference) - 1]
    raise _invalid(
        "option_not_found",
        option=reference,
        options=", ".join(option.name for option in pick.options),
    )


def _closes_at(call: ServiceCall) -> datetime | None:
    """Return when voting closes."""
    closes_at: datetime | None = call.data.get(ATTR_CLOSES_AT)
    closes_in: timedelta | None = call.data.get(ATTR_CLOSES_IN)
    if closes_in is not None:
        closes_at = dt_util.utcnow() + closes_in
    if closes_at is None:
        return None
    closes_at = dt_util.as_utc(closes_at)
    if closes_at <= dt_util.utcnow():
        raise _invalid("closes_in_past")
    return closes_at


async def _async_require_admin(call: ServiceCall) -> None:
    """Refuse people who are not administrators. Automations are fine."""
    if call.context.user_id is None:
        return
    user = await call.hass.auth.async_get_user(call.context.user_id)
    if user is None or not user.is_admin:
        raise Unauthorized(context=call.context)


async def _async_create_pick(call: ServiceCall) -> ServiceResponse:
    coordinator = _coordinator(call)
    allowed = coordinator.data.capabilities
    options: list[str] = call.data[ATTR_OPTIONS]
    if not allowed.min_options <= len(options) <= allowed.max_options:
        raise _invalid(
            "wrong_number_of_options",
            min=str(allowed.min_options),
            max=str(allowed.max_options),
        )
    if len({option.casefold() for option in options}) < len(options):
        raise _invalid("duplicate_options")
    mode = call.data[ATTR_MODE].upper()
    if mode not in allowed.picker_modes:
        raise _invalid(
            "unknown_mode",
            mode=call.data[ATTR_MODE],
            modes=", ".join(allowed.picker_modes).lower(),
        )
    closes_at = _closes_at(call)
    if mode == GROUP and closes_at is None:
        raise _invalid("closing_time_required")
    created = await async_run(
        coordinator,
        coordinator.client.create_pick(
            call.data[ATTR_TITLE],
            options,
            picker_mode=mode,
            closes_at=closes_at,
            description=call.data.get(ATTR_DESCRIPTION),
            show_votes_before_close=call.data[ATTR_SHOW_VOTES],
        ),
    )
    return {
        "list_id": created.id,
        "share_url": f"{coordinator.website}/pick/{created.id}",
        "lists_left": coordinator.data.account.remaining,
    }


async def _async_vote(call: ServiceCall) -> None:
    voter: HouseholdVoter | None
    if action := call.data.get(ATTR_VOTE_ACTION):
        coordinator, pick, option, voter = _parse_vote_action(call, action)
    else:
        coordinator, pick = _find_pick(call)
        option = _find_option(pick, call.data[ATTR_OPTION])
        voter = None
        if person := call.data.get(ATTR_VOTER):
            voter = next(
                (
                    voter
                    for voter in household(coordinator.config_entry)
                    if voter.person == person
                ),
                None,
            )
            if voter is None:
                raise _invalid("voter_not_found", person=person)

    if voter and voter.has_voted(pick):
        raise _invalid("already_voted", name=voter.name, title=pick.title)
    if voter and not voter.is_account_holder:
        if not pick.can_cast_household_votes:
            raise _invalid("household_cannot_vote", title=pick.title)
        vote = coordinator.client.household_vote(
            pick.id, option.id, voter_key=voter.key, voter_name=voter.name
        )
    else:
        if not pick.can_vote:
            raise _invalid("cannot_vote", title=pick.title)
        vote = coordinator.client.vote(pick.id, option.id)
    await async_run(coordinator, vote)


def _parse_vote_action(
    call: ServiceCall, action: str
) -> tuple[ListOrPickCoordinator, Pick, Option, HouseholdVoter]:
    """Read the action of a notification button made by get_vote_requests."""
    match action.split(":"):
        case [prefix, pick_id, index, voter_id] if (
            prefix == VOTE_ACTION_PREFIX and index.isdecimal()
        ):
            for coordinator in _coordinators(call):
                for voter in household(coordinator.config_entry):
                    if voter.id != voter_id:
                        continue
                    if (pick := coordinator.picks.get(pick_id)) is None:
                        raise _invalid("pick_not_found", pick=pick_id)
                    if int(index) < len(pick.options):
                        return coordinator, pick, pick.options[int(index)], voter
    raise _invalid("invalid_vote_action")


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _describe(coordinator: ListOrPickCoordinator, pick: Pick) -> dict[str, Any]:
    """Return a pick for scripts and cards."""
    return {
        "list_id": pick.id,
        "config_entry_id": coordinator.config_entry.entry_id,
        "title": pick.title,
        "type": pick.type,
        "mode": pick.picker_mode.lower(),
        "status": pick.status.lower(),
        "my_role": pick.my_role,
        "creator_name": pick.creator_name,
        "closes_at": _iso(pick.due_date),
        "close_when_all_voted": pick.close_when_all_voted,
        "completed_at": _iso(pick.completed_at),
        "winner": pick.winner.name if pick.winner else None,
        "picked_by": picked_by(pick),
        "total_votes": pick.votes.total,
        "options": [
            {
                "id": option.id,
                "name": option.name,
                "image_url": option.image_url,
                "votes": None
                if pick.votes.counts is None
                else pick.votes.counts.get(option.id, 0),
            }
            for option in pick.options
        ],
        "household": [
            {
                "person": voter.person,
                "name": voter.name,
                "voted": voter.has_voted(pick),
                "can_vote": voter.can_vote(pick),
                "tablet_voting": voter.tablet_voting,
                "vote_url": coordinator.voter_url(pick, voter, "card")
                if voter.tablet_voting
                else None,
            }
            for voter in household(coordinator.config_entry)
        ],
        "can_vote": pick.can_vote,
        "can_close": pick.can_close,
        "can_resolve_tie": pick.can_resolve_tie,
        "can_extend": pick.can_extend,
        "can_delete": pick.can_delete,
        "can_remind": pick.can_remind,
        "share_url": pick.share_url,
        "qr_url": share_url(pick.share_url, "qr"),
    }


async def _async_get_picks(call: ServiceCall) -> ServiceResponse:
    coordinators = _coordinators(call)
    picks = [
        _describe(coordinator, pick)
        for coordinator in coordinators
        for pick in coordinator.picks.values()
    ]
    accounts: list[dict[str, Any]] = [
        {
            "config_entry_id": coordinator.config_entry.entry_id,
            "name": coordinator.data.account.display_name,
            "lists_left": coordinator.data.account.remaining,
            "monthly_limit": coordinator.data.account.monthly_limit,
            "resets_at": _iso(coordinator.data.account.resets_at),
            "start_url": share_url(f"{coordinator.website}/get", "card"),
        }
        for coordinator in coordinators
    ]
    if call.data[ATTR_INCLUDE_QR]:

        def add_qr() -> None:
            for pick in picks:
                pick["qr_image"] = qr_image(share_url(pick["share_url"], "card"))
                for voter in pick["household"]:
                    if url := voter["vote_url"]:
                        voter["qr_image"] = qr_image(url)
            for account in accounts:
                account["start_qr_image"] = qr_image(account["start_url"])

        await call.hass.async_add_executor_job(add_qr)
    return {"accounts": [*accounts], "picks": [*picks]}


async def _async_get_vote_requests(call: ServiceCall) -> ServiceResponse:
    """Return a notification for everyone at home who still has to vote.

    Blueprints send them. This integration never sends a notification itself.
    """
    coordinator, pick = _find_pick(call)

    def link(voter: HouseholdVoter) -> str:
        # The account holder is signed in on their phone, and the plain link opens the app
        personal = (
            None
            if voter.is_account_holder
            else coordinator.voter_url(pick, voter, "notification")
        )
        return personal or share_url(pick.share_url, "notification")

    requests: list[JsonValueType] = [
        {
            "person": voter.person,
            "name": voter.name,
            "notify_action": voter.notify_action,
            "title": pick.title,
            "message": " / ".join(option.name for option in pick.options),
            "data": {
                "tag": f"list_or_pick_{pick.id}",
                "url": link(voter),
                "clickAction": link(voter),
                "actions": [
                    {
                        "action": f"{VOTE_ACTION_PREFIX}:{pick.id}:{index}:{voter.id}",
                        "title": option.name,
                    }
                    for index, option in enumerate(pick.options)
                ],
            },
        }
        for voter in household(coordinator.config_entry)
        if voter.can_vote(pick)
    ]
    return {"list_id": pick.id, "requests": requests}


async def _async_close(call: ServiceCall) -> None:
    await _async_require_admin(call)
    coordinator, pick = _find_pick(call)
    option = _find_option(pick, call.data[ATTR_OPTION])
    tie = pick.status == TIE_PENDING
    if not (pick.can_resolve_tie if tie else pick.can_close):
        raise _invalid("cannot_close", title=pick.title)
    await async_run(coordinator, coordinator.client.close(pick.id, option.id, tie=tie))


async def _async_extend(call: ServiceCall) -> None:
    coordinator, pick = _find_pick(call)
    closes_at = _closes_at(call)
    assert closes_at
    if not pick.can_extend:
        raise _invalid("cannot_extend", title=pick.title)
    await async_run(coordinator, coordinator.client.extend(pick.id, closes_at))


async def _async_remind(call: ServiceCall) -> None:
    coordinator, pick = _find_pick(call)
    await async_run(coordinator, coordinator.client.remind(pick.id))


async def _async_delete_pick(call: ServiceCall) -> None:
    await _async_require_admin(call)
    coordinator, pick = _find_pick(call)
    if not pick.can_delete:
        raise _invalid("cannot_delete", title=pick.title)
    await async_run(coordinator, coordinator.client.delete(pick.id))


async def _async_track_shared_pick(call: ServiceCall) -> ServiceResponse:
    coordinator = _coordinator(call)
    link: str = call.data[ATTR_LINK]
    match [part for part in urlparse(link).path.split("/") if part]:
        case [*_, "share", share_code]:
            opened = coordinator.client.open_shared(pick_id=None, share_code=share_code)
        case [*_, "pick" | "list" | "vote", pick_id]:
            opened = coordinator.client.open_shared(pick_id=pick_id, share_code=None)
        case [code] if "://" not in link:
            # A list id is a UUID. Share codes are shorter.
            is_id = len(code) == 36
            opened = coordinator.client.open_shared(
                pick_id=code if is_id else None, share_code=None if is_id else code
            )
        case _:
            raise _invalid("invalid_link")
    return {"list_id": await async_run(coordinator, opened)}


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions."""
    option: Fields = {vol.Required(ATTR_OPTION): NAME}
    optional, only = SupportsResponse.OPTIONAL, SupportsResponse.ONLY
    none = SupportsResponse.NONE
    for name, handler, schema, response in (
        ("create_pick", _async_create_pick, CREATE_PICK_SCHEMA, optional),
        ("vote", _async_vote, VOTE_SCHEMA, none),
        (
            "get_picks",
            _async_get_picks,
            vol.Schema(
                {**ENTRY, vol.Optional(ATTR_INCLUDE_QR, default=False): cv.boolean}
            ),
            only,
        ),
        ("get_vote_requests", _async_get_vote_requests, vol.Schema(PICK), only),
        ("close", _async_close, vol.Schema({**PICK, **option}), none),
        (
            "extend",
            _async_extend,
            vol.All(
                vol.Schema({**PICK, **CLOSES}),
                cv.has_at_least_one_key(ATTR_CLOSES_AT, ATTR_CLOSES_IN),
            ),
            none,
        ),
        ("remind", _async_remind, vol.Schema(PICK), none),
        ("delete_pick", _async_delete_pick, vol.Schema(PICK), none),
        (
            "track_shared_pick",
            _async_track_shared_pick,
            vol.Schema({**ENTRY, vol.Required(ATTR_LINK): NAME}),
            optional,
        ),
    ):
        hass.services.async_register(
            DOMAIN, name, handler, schema=schema, supports_response=response
        )
