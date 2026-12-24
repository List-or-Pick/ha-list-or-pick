"""Closing a pick once everyone at home has voted."""

from datetime import timedelta
from typing import Any

import pytest

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .conftest import API, GROUP_ID

PATH = f"/api/lists/{GROUP_ID}/due-date"
VOTED = {
    "total": 2,
    "showResults": True,
    "hasVoted": True,
    "myVote": "a",
    "household": [{"voterKey": "key-sam", "voterName": "Sam", "optionId": "a"}],
}


def _set_option(hass: HomeAssistant, entry: Any, value: bool) -> None:
    hass.config_entries.async_update_entry(entry, options={"close_when_voted": value})


async def test_closes_once(
    hass: HomeAssistant, server: Any, loaded: Any, refresh: Any
) -> None:
    server.pick["votes"] = {**VOTED, "household": []}
    await refresh()
    assert not server.calls("PUT", PATH)

    seen: list[str] = []
    loaded.runtime_data.async_listen_activity(lambda item: seen.append(item.type))
    server.pick["votes"] = VOTED
    await refresh()
    [body] = server.calls("PUT", PATH)
    closes_at = dt_util.parse_datetime(body["dueDate"])
    assert timedelta() < closes_at - dt_util.utcnow() <= timedelta(seconds=10)
    # Looks again soon, because the winner is about to be known
    assert loaded.runtime_data.update_interval < timedelta(seconds=20)

    server.pick["dueDate"] = body["dueDate"]
    await refresh()
    assert len(server.calls("PUT", PATH)) == 1
    assert seen == ["everyone_voted"]

    # Someone gave it more time, so it stays open until then
    later = dt_util.utcnow() + timedelta(minutes=20)
    server.pick["dueDate"] = later.isoformat()
    await refresh()
    assert len(server.calls("PUT", PATH)) == 1
    assert loaded.runtime_data.update_interval > timedelta(seconds=50)


async def test_decides_at_once(server: Any, loaded: Any, refresh: Any) -> None:
    path = f"{API}/picks/{GROUP_ID}/close-by-votes"
    server.features.append("close_by_votes")
    # The server doesn't see the last vote yet
    server.answer("POST", path, 409, {"message": "Try again"})
    server.answer("POST", path, 204)
    server.pick["votes"] = VOTED
    await refresh()
    assert loaded.runtime_data.update_interval > timedelta(seconds=10)
    await refresh()
    assert server.calls("POST", path) == [{"expectedVotes": 2}] * 2
    assert not server.calls("PUT", PATH)
    # Looks for the winner right away, once
    assert loaded.runtime_data.update_interval == timedelta(seconds=2)
    server.pick["dueDate"] = dt_util.utcnow().isoformat()
    await refresh()
    assert loaded.runtime_data.update_interval > timedelta(seconds=10)
    assert len(server.calls("POST", path)) == 2


async def test_tries_again(server: Any, loaded: Any, refresh: Any) -> None:
    server.answer("PUT", PATH, 500)
    server.answer("PUT", PATH, 204)
    server.pick["votes"] = VOTED
    await refresh()
    await refresh()
    await refresh()
    assert len(server.calls("PUT", PATH)) == 2


async def test_turned_off(
    hass: HomeAssistant, server: Any, loaded: Any, refresh: Any
) -> None:
    _set_option(hass, loaded, False)
    server.pick["votes"] = VOTED
    await refresh()
    assert not server.calls("PUT", PATH)
    _set_option(hass, loaded, True)
    await refresh()
    assert len(server.calls("PUT", PATH)) == 1


@pytest.mark.parametrize(
    "change",
    [
        {"pickerMode": "SINGLE"},
        {"status": "TIE_PENDING"},
        {"myRole": "recipient", "canExtend": False},
        {"dueDate": "2020-01-01T00:00:00Z"},
    ],
)
async def test_leaves_alone(
    server: Any, loaded: Any, refresh: Any, change: dict[str, Any]
) -> None:
    server.pick.update({"votes": VOTED, **change})
    await refresh()
    assert not server.calls("PUT", PATH)


async def test_one_voter(
    hass: HomeAssistant, server: Any, loaded: Any, refresh: Any
) -> None:
    sam = next(s for s in loaded.subentries.values() if s.title == "Sam")
    hass.config_entries.async_remove_subentry(loaded, sam.subentry_id)
    await hass.async_block_till_done()
    server.pick["votes"] = {**VOTED, "household": []}
    await refresh()
    assert not server.calls("PUT", PATH)
