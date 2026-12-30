"""Devices, entities and events."""

from datetime import timedelta
from http import HTTPStatus
from typing import Any
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import async_capture_events
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)

from custom_components.list_or_pick.const import DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr, issue_registry as ir
from homeassistant.util import dt as dt_util

from .conftest import API, GROUP_ID, SINGLE_ID, TOKEN, USER_ID

ACTIVITY = "event.list_or_pick_alex_activity"


def value(hass: HomeAssistant, entity_id: str) -> str:
    state = hass.states.get(entity_id)
    assert state, f"{entity_id} not in {hass.states.async_entity_ids()}"
    return state.state


async def test_states(hass: HomeAssistant, loaded: Any) -> None:
    assert value(hass, "sensor.list_or_pick_alex_tonight") == "Dinner tonight?"
    tonight = hass.states.get("sensor.list_or_pick_alex_tonight")
    assert tonight.attributes["phase"] == "voting"
    assert value(hass, "sensor.list_or_pick_alex_lists_left") == "2"
    assert value(hass, "sensor.list_or_pick_alex_open_picks") == "2"
    assert hass.states.get("sensor.list_or_pick_alex_unread_notifications") is None
    assert value(hass, "sensor.list_or_pick_alex_dinner_tonight_status") == "active"
    assert value(hass, "sensor.list_or_pick_alex_dinner_tonight_winner") == "unknown"
    assert (
        value(hass, "sensor.list_or_pick_alex_dinner_tonight_closes")
        == "2030-01-05T18:00:00+00:00"
    )
    assert value(hass, "sensor.list_or_pick_alex_movie_closes") == "unknown"
    assert value(hass, "binary_sensor.list_or_pick_alex_dinner_tonight_tie") == "off"
    assert (
        value(hass, "button.list_or_pick_alex_dinner_tonight_send_reminder")
        == "unavailable"
    )
    assert value(hass, "button.list_or_pick_alex_movie_send_reminder") == "unknown"
    votes = hass.states.get("sensor.list_or_pick_alex_dinner_tonight_votes")
    assert votes.state == "0"
    assert votes.attributes["counts"] is None
    assert votes.attributes["household_waiting"] == ["person.alex", "person.sam"]
    movie = hass.states.get("sensor.list_or_pick_alex_movie_votes")
    assert movie.attributes["household_waiting"] == ["person.alex"]


async def test_tonight_skips_what_nobody_here_can_decide(
    hass: HomeAssistant, server: Any, loaded: Any, refresh: Any
) -> None:
    """A list someone else has to pick from may stay open for months."""
    del server.picks[0]
    server.picks[0].update(myRole="creator", canVote=False)
    await refresh()
    assert value(hass, "sensor.list_or_pick_alex_tonight") == "unknown"
    assert value(hass, "sensor.list_or_pick_alex_open_picks") == "1"

    # With a deadline it is worth showing
    server.picks[0]["dueDate"] = "2030-01-05T18:00:00Z"
    await refresh()
    assert value(hass, "sensor.list_or_pick_alex_tonight") == "Movie"


async def test_devices(hass: HomeAssistant, server: Any, loaded: Any) -> None:
    registry = dr.async_get(hass)
    account = registry.async_get_device_by_identifier(
        (DOMAIN, USER_ID), loaded.entry_id
    )
    pick = registry.async_get_child_device_by_identifier(
        (DOMAIN, f"{USER_ID}_{GROUP_ID}"), loaded.entry_id
    )
    assert account
    assert pick
    assert pick.name == "Dinner tonight?"
    assert pick.parent_device_id == account.id


async def test_pick_comes_and_goes(
    hass: HomeAssistant, server: Any, loaded: Any, refresh: Any
) -> None:
    group = server.picks.pop(0)
    await refresh()
    assert (
        value(hass, "sensor.list_or_pick_alex_dinner_tonight_status") == "unavailable"
    )
    await refresh()
    assert hass.states.get("sensor.list_or_pick_alex_dinner_tonight_status") is None
    registry = dr.async_get(hass)
    identifier = ((DOMAIN, f"{USER_ID}_{GROUP_ID}"), loaded.entry_id)
    assert registry.async_get_child_device_by_identifier(*identifier) is None

    server.picks.append(group)
    await refresh()
    assert value(hass, "sensor.list_or_pick_alex_dinner_tonight_status") == "active"

    # Removed while Home Assistant was off
    await hass.config_entries.async_unload(loaded.entry_id)
    server.picks.clear()
    await hass.config_entries.async_setup(loaded.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get_child_device_by_identifier(*identifier) is None
    assert value(hass, "sensor.list_or_pick_alex_tonight") == "unknown"


async def test_events(
    hass: HomeAssistant, server: Any, loaded: Any, refresh: Any
) -> None:
    seen: list[tuple[str, str]] = []

    @callback
    def on_change(event: Any) -> None:
        if event.data["entity_id"] == ACTIVITY and event.data["new_state"]:
            new = event.data["new_state"]
            winner = hass.states.get("sensor.list_or_pick_alex_dinner_tonight_winner")
            seen.append((new.attributes.get("event_type"), winner and winner.state))

    hass.bus.async_listen("state_changed", on_change)
    assert value(hass, ACTIVITY) == "unknown"

    server.pick["votes"] |= {
        "total": 2,
        "hasVoted": True,
        "household": [{"voterKey": "key-sam", "voterName": "Sam"}],
    }
    await refresh()
    assert [kind for kind, _ in seen] == ["vote_cast", "everyone_voted"]
    await refresh()
    assert len(seen) == 2

    soon = dt_util.utcnow() + timedelta(minutes=10)
    server.pick["dueDate"] = soon.isoformat()
    await refresh()
    server.pick.update({"status": "TIE_PENDING", "requiresTieBreak": True})
    await refresh()
    assert value(hass, "binary_sensor.list_or_pick_alex_dinner_tonight_tie") == "on"
    server.pick.update(
        {
            "status": "COMPLETED",
            "requiresTieBreak": False,
            "selectedOptionId": "a",
            "winnerPickedBy": "LISTER",
            "completedAt": dt_util.utcnow().isoformat(),
        }
    )
    await refresh()
    # The entities already show the winner when the event arrives
    assert seen[2:] == [
        ("closing_soon", "unknown"),
        ("tie", "unknown"),
        ("winner", "Tacos"),
    ]
    winner = hass.states.get("sensor.list_or_pick_alex_dinner_tonight_winner")
    assert winner.attributes["picked_by"] == "lister"
    assert value(hass, "sensor.list_or_pick_alex_dinner_tonight_closes") == "unknown"

    server.picks.append({**server.picks[1], "id": "new", "title": "New"})
    server.picks[1] |= {"status": "COMPLETED", "winnerPickedBy": "AUTO"}
    await refresh()
    assert [kind for kind, _ in seen[5:]] == ["closed_no_winner", "pick_started"]


async def test_restart_is_silent(hass: HomeAssistant, server: Any, entry: Any) -> None:
    server.pick.update({"status": "COMPLETED", "selectedOptionId": "a"})
    changes = async_capture_events(hass, "state_changed")
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert not [
        c
        for c in changes
        if c.data["entity_id"] == ACTIVITY
        and c.data["new_state"].attributes.get("event_type")
    ]


async def test_quick_and_old_decisions(
    hass: HomeAssistant, server: Any, loaded: Any, refresh: Any
) -> None:
    """A pick that starts and ends between two looks still has a winner."""
    decided = {**server.picks[1], "status": "COMPLETED", "selectedOptionId": "m1"}
    server.picks.append({**decided, "id": "old", "completedAt": "2020-01-01T10:00:00Z"})
    await refresh()
    assert value(hass, ACTIVITY) == "unknown"
    server.picks.append(
        {**decided, "id": "quick", "completedAt": dt_util.utcnow().isoformat()}
    )
    await refresh()
    assert hass.states.get(ACTIVITY).attributes["event_type"] == "winner"


async def test_unknown_status(
    hass: HomeAssistant, server: Any, loaded: Any, refresh: Any
) -> None:
    server.pick["status"] = "PAUSED"
    await refresh()
    state = hass.states.get("sensor.list_or_pick_alex_dinner_tonight_status")
    assert state.state == "unknown"
    assert state.attributes["status_raw"] == "PAUSED"


@pytest.mark.parametrize(
    ("privacy", "names"),
    [("initial", ["M."]), ("full", ["Mo"]), ("hidden", [])],
)
async def test_voter_names(
    hass: HomeAssistant, server: Any, entry: Any, privacy: str, names: list[str]
) -> None:
    server.pick["votes"] |= {
        "showResults": True,
        "myVote": "a",
        "hasVoted": True,
        "counts": [{"optionId": "a", "count": 2}],
        "voters": [{"displayName": "Mo"}, {"isGuest": True}],
    }
    hass.config_entries.async_update_entry(entry, options={"voter_names": privacy})
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    attributes = hass.states.get(
        "sensor.list_or_pick_alex_dinner_tonight_votes"
    ).attributes
    assert attributes["voters"] == names
    assert attributes["counts"] == {"Tacos": 2, "Ramen": 0, "Pizza": 0}
    assert attributes["my_vote"] == "Tacos"


async def test_my_vote(hass: HomeAssistant, server: Any, loaded: Any) -> None:
    select = hass.states.get("select.list_or_pick_alex_movie_my_vote")
    # Two options with the same name stay apart
    assert select.attributes["options"] == ["Up", "Up (2)"]
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": "select.list_or_pick_alex_movie_my_vote", "option": "Up (2)"},
        blocking=True,
    )
    assert server.calls("POST", f"/api/lists/{SINGLE_ID}/vote") == [{"itemId": "m2"}]


async def test_remind(hass: HomeAssistant, server: Any, loaded: Any) -> None:
    path = f"/api/lists/{SINGLE_ID}/remind"

    async def press() -> None:
        await hass.services.async_call(
            "button",
            "press",
            {"entity_id": "button.list_or_pick_alex_movie_send_reminder"},
            blocking=True,
        )

    await press()
    assert len(server.calls("POST", path)) == 1
    server.answer("POST", path, 429, {"message": "Too soon"}, Retry_After="60")
    with pytest.raises(HomeAssistantError, match="Too soon"):
        await press()
    server.answers[("POST", path)] = [(400, {"message": "No"}, {})]
    with pytest.raises(ServiceValidationError, match="No"):
        await press()
    server.answers[("POST", path)] = [(500, None, {})]
    with pytest.raises(HomeAssistantError, match="can't be reached"):
        await press()


async def test_qr(hass: HomeAssistant, loaded: Any, hass_client: Any) -> None:
    client = await hass_client()
    response = await client.get(
        "/api/image_proxy/image.list_or_pick_alex_dinner_tonight_voting_qr_code"
    )
    assert response.status == HTTPStatus.OK
    assert (await response.read()).startswith(b"\x89PNG")


async def test_disconnected(
    hass: HomeAssistant, server: Any, loaded: Any, refresh: Any
) -> None:
    server.answer("GET", f"{API}/snapshot", 401, {"message": "Unauthorized"})
    await refresh()
    assert (
        value(hass, "sensor.list_or_pick_alex_dinner_tonight_status") == "unavailable"
    )
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == ["reauth"]


@pytest.mark.parametrize("status", [429, 500, 200])
async def test_server_trouble(
    hass: HomeAssistant, server: Any, entry: Any, status: int
) -> None:
    server.answer("GET", f"{API}/snapshot", status, {"odd": True}, Retry_After="90")
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_unsupported_version(
    hass: HomeAssistant, server: Any, entry: Any
) -> None:
    server.answer("GET", f"{API}/status", 200, {"minSupportedVersion": "99.0.0"})
    server.answer("GET", f"{API}/status", 500)
    server.answer("GET", f"{API}/status", 200, {})
    await hass.config_entries.async_setup(entry.entry_id)
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, "unsupported_version")
    # Not being able to check changes nothing
    await hass.config_entries.async_reload(entry.entry_id)
    assert issues.async_get_issue(DOMAIN, "unsupported_version")
    await hass.config_entries.async_reload(entry.entry_id)
    assert not issues.async_get_issue(DOMAIN, "unsupported_version")


@pytest.mark.parametrize("status", [204, 500])
async def test_remove(
    hass: HomeAssistant, server: Any, loaded: Any, status: int
) -> None:
    server.answer("DELETE", f"{API}/tokens/self", status)
    await hass.config_entries.async_remove(loaded.entry_id)
    assert len(server.calls("DELETE", f"{API}/tokens/self")) == 1


async def test_diagnostics(
    hass: HomeAssistant, server: Any, loaded: Any, refresh: Any, hass_client: Any
) -> None:
    server.pick["selectedOptionId"] = "place-tacos"
    server.pick["options"][0]["id"] = "place-tacos"
    server.pick["votes"] = {
        "total": 2,
        "myVote": "place-tacos",
        "counts": [{"optionId": "place-tacos", "count": 2}],
        "voters": [{"displayName": "Mo"}],
        "household": [
            {"voterKey": "key-sam", "voterName": "Sam", "optionId": "place-tacos"}
        ],
    }
    await refresh()
    result = await get_diagnostics_for_config_entry(hass, hass_client, loaded)
    text = str(result)
    for secret in (
        TOKEN,
        "Alex",
        "Sam",
        "Beth",
        "'Mo'",
        "key-sam",
        "Tacos",
        "place-tacos",
        "/api/photo",
        "listorpick.com/pick",
        # Whoever has the id of a pick can open it
        GROUP_ID,
        SINGLE_ID,
    ):
        assert secret not in text
    pick = result["snapshot"]["picks"][0]
    assert (pick["status"], pick["votes"]["total"]) == ("ACTIVE", 2)


async def test_card(
    hass: HomeAssistant, server: Any, entry: Any, hass_client: Any
) -> None:
    hass.config.components.add("frontend")
    with patch(
        "custom_components.list_or_pick.tonight_card.add_extra_js_url"
    ) as add_url:
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    url = add_url.call_args.args[1]
    client = await hass_client()
    response = await client.get(url)
    assert response.status == HTTPStatus.OK
    assert "list-or-pick-tonight" in await response.text()
    assert (await client.get("/list_or_pick/card/outfit.woff2")).status == HTTPStatus.OK


async def test_unchanged_is_cheap(
    hass: HomeAssistant, server: Any, loaded: Any, refresh: Any
) -> None:
    before = loaded.runtime_data.data
    with patch.object(loaded.runtime_data, "async_update_listeners") as update:
        await refresh()
    assert loaded.runtime_data.data is before
    update.assert_not_called()
