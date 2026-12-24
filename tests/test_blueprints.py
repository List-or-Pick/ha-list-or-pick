"""The ready-made automations, run as real automations."""

import asyncio
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

import pytest
from pytest_homeassistant_custom_component.common import (
    async_fire_time_changed,
    async_mock_service,
)

from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from .conftest import API, GROUP_ID

ACTIVITY = "event.list_or_pick_alex_activity"
FOLDER = Path(__file__).parent.parent / "blueprints"


@pytest.fixture
async def automation(hass: HomeAssistant, tmp_path: Path) -> AsyncGenerator[Any]:
    """Start an automation from a blueprint."""

    async def _automation(name: str, **inputs: Any) -> None:
        (tmp_path / "blueprints").symlink_to(FOLDER)
        hass.config.config_dir = str(tmp_path)
        assert await async_setup_component(
            hass,
            "automation",
            {
                "automation": {
                    "alias": "Test",
                    "use_blueprint": {
                        "path": f"list_or_pick/{name}.yaml",
                        "input": inputs,
                    },
                }
            },
        )
        await hass.async_block_till_done()
        assert hass.states.get("automation.test").state == "on"

    yield _automation
    await hass.services.async_call(
        "automation", "turn_off", {"entity_id": "automation.test"}, blocking=True
    )


@pytest.mark.parametrize("only_home", [False, True])
async def test_vote_by_phone(
    hass: HomeAssistant,
    server: Any,
    loaded: Any,
    refresh: Any,
    automation: Any,
    only_home: bool,
) -> None:
    sent = async_mock_service(hass, "notify", "mobile_app_sam")
    hass.states.async_set("person.sam", "not_home")
    group = server.picks.pop(0)
    await refresh()
    await refresh()
    await automation("household_vote_by_phone", activity=ACTIVITY, only_home=only_home)
    server.picks.insert(0, group)
    await refresh()
    if only_home:
        assert not sent
        return
    assert len(sent) == 1
    assert sent[0].data["title"] == "Dinner tonight?"
    button = sent[0].data["data"]["actions"][2]
    assert button["title"] == "Pizza"

    hass.bus.async_fire("mobile_app_notification_action", {"action": "OTHER"})
    hass.bus.async_fire("mobile_app_notification_action", {"action": button["action"]})
    await hass.async_block_till_done()
    votes = server.calls("POST", f"{API}/picks/{GROUP_ID}/household-votes")
    assert votes == [{"itemId": "c", "voterKey": "key-sam", "voterName": "Sam"}]

    # Coming back after an outage is not a new pick
    server.answers[("GET", f"{API}/snapshot")] = [(500, None, {})]
    await refresh()
    del server.answers[("GET", f"{API}/snapshot")]
    await refresh()
    assert len(sent) == 1


@pytest.mark.freeze_time("2026-12-24 12:00:00-08:00")
@pytest.mark.parametrize("quiet", [False, True])
async def test_winner_moment(
    hass: HomeAssistant,
    server: Any,
    loaded: Any,
    refresh: Any,
    automation: Any,
    freezer: Any,
    quiet: bool,
) -> None:
    lights = async_mock_service(hass, "light", "turn_on")
    said = async_mock_service(hass, "tts", "speak")
    snapshot = async_mock_service(hass, "scene", "create")
    restored = async_mock_service(hass, "scene", "turn_on")
    await automation(
        "winner_moment",
        activity=ACTIVITY,
        lights=["light.sofa"],
        speakers=["media_player.kitchen"],
        voice="tts.home",
        **({"quiet_start": "11:00:00", "quiet_end": "13:00:00"} if quiet else {}),
    )
    server.pick.update(status="COMPLETED", selectedOptionId="a")
    await loaded.runtime_data.async_refresh()
    for _ in range(12):
        # The automation waits between pulses, so waiting until it is done would hang
        for _ in range(50):
            await asyncio.sleep(0)
        freezer.tick(1)
        async_fire_time_changed(hass)
    await hass.async_block_till_done()
    if quiet:
        assert not lights
        assert not said
        return
    assert said[0].data["message"] == "The couch has spoken: Tacos"
    assert snapshot[0].data["snapshot_entities"] == ["light.sofa"]
    assert len(lights) == 6
    assert restored[0].data["entity_id"] == [f"scene.{snapshot[0].data['scene_id']}"]


@pytest.mark.freeze_time("2026-12-24 18:59:50-08:00")
@pytest.mark.parametrize(
    ("ideas", "home", "remaining", "expected"),
    [
        (["Up", "Coco", "Cars", "Brave"], 2, 2, ["Up", "Coco", "Cars"]),
        (["Up"], 2, None, ["Heat", "Alien"]),
        (["Up", "Coco"], 1, 2, None),
        (["Up", "Coco"], 2, 0, "No lists are left this month."),
    ],
)
async def test_weekly_pick_night(
    hass: HomeAssistant,
    server: Any,
    loaded: Any,
    refresh: Any,
    automation: Any,
    ideas: list[str],
    home: int,
    remaining: int | None,
    expected: Any,
) -> None:
    async def get_items(call: ServiceCall) -> Any:
        return {"todo.movies": {"items": [{"summary": idea} for idea in ideas]}}

    hass.services.async_register(
        "todo", "get_items", get_items, supports_response=SupportsResponse.ONLY
    )
    told = async_mock_service(hass, "notify", "me")
    server.answer("POST", "/api/lists", 201, {"listId": "new"})
    server.account["remaining"] = remaining
    await refresh()
    for number, person in enumerate(("person.alex", "person.sam")):
        hass.states.async_set(person, "home" if number < home else "not_home")
    await automation(
        "weekly_pick_night",
        lists_left="sensor.list_or_pick_alex_lists_left",
        backlog=["todo.movies"],
        options=["Heat", "Alien"],
        people=["person.alex", "person.sam"],
        notify=[{"action": "notify.me", "data": {"message": "{{ reason }}"}}],
    )
    async_fire_time_changed(hass, dt_util.parse_datetime("2026-12-24 19:00:01-08:00"))
    await hass.async_block_till_done()
    created = [
        list(body["itemNames"].values()) for body in server.calls("POST", "/api/lists")
    ]
    assert created == ([expected] if isinstance(expected, list) else [])
    assert [call.data["message"] for call in told] == (
        [expected] if isinstance(expected, str) else []
    )
