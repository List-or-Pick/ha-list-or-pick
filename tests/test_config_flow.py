"""Connecting an account, options and voters."""

import asyncio
from typing import Any

import pytest

from custom_components.list_or_pick.const import DOMAIN
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from .conftest import API, TOKEN as OLD_TOKEN, USER_ID

START = {
    "device_code": "device",
    "user_code": "ABCD-EFGH",
    "verification_uri": "https://listorpick.com/link",
    "verification_uri_complete": "https://listorpick.com/link?code=ABCD-EFGH&x=1",
    "expires_in": 600,
    "interval": 0,
}
TOKEN = {
    "access_token": "new-token",
    "token_type": "Bearer",
    "user": {"user_id": USER_ID, "display_name": "Alex"},
}
PENDING = {"error": "authorization_pending"}
SUBMIT = {"advanced": {"server": "production"}}


async def settle(hass: HomeAssistant, flow_id: str) -> dict[str, Any]:
    """Wait for the code to be handled and continue."""
    await hass.async_block_till_done(wait_background_tasks=True)
    return await hass.config_entries.flow.async_configure(flow_id)


async def start(hass: HomeAssistant, server: Any, *answers: Any) -> dict[str, Any]:
    """Go to the end of the code step."""
    server.answer("POST", f"{API}/device-link/start", 200, START)
    for answer in answers:
        status = 200 if "access_token" in answer else 400
        server.answer("POST", f"{API}/device-link/token", status, answer)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], SUBMIT)
    assert result["type"] is FlowResultType.SHOW_PROGRESS
    assert result["description_placeholders"]["code"] == "ABCD-EFGH"
    assert "code=ABCD-EFGH&amp;x=1" in result["description_placeholders"]["qr"]
    return await settle(hass, result["flow_id"])


async def test_connect_without_people(hass: HomeAssistant, server: Any) -> None:
    result = await start(hass, server, PENDING, TOKEN)
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "List or Pick (Alex)"
    assert result["data"] == {"token": "new-token", "server": "production"}
    assert result["result"].unique_id == USER_ID
    assert server.calls("POST", f"{API}/device-link/start")[0]["client"] == (
        "home_assistant"
    )
    assert server.headers[0]["User-Agent"].startswith("HomeAssistant/")
    assert not server.calls("DELETE", f"{API}/tokens/self")


async def test_connect_with_household(hass: HomeAssistant, server: Any) -> None:
    hass.states.async_set("person.alex", "home", {"friendly_name": "Alex"})
    hass.states.async_set("person.sam", "home", {"friendly_name": "Sam"})
    result = await start(hass, server, TOKEN)
    assert result["step_id"] == "household"
    suggested = {
        str(key): (key.description or {}).get("suggested_value")
        for key in result["data_schema"].schema
    }
    assert suggested == {"people": ["person.alex", "person.sam"], "me": "person.alex"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"people": ["person.sam"], "me": "person.alex"}
    )
    await hass.async_block_till_done()
    voters = [s.data for s in result["result"].subentries.values()]
    assert [(v["display_name"], v["is_account_holder"]) for v in voters] == [
        ("Alex", True),
        ("Sam", False),
    ]
    assert len({v["voter_key"] for v in voters}) == 2
    assert all(16 <= len(v["voter_key"]) <= 64 for v in voters)


async def test_closing_after_approval_revokes(hass: HomeAssistant, server: Any) -> None:
    hass.states.async_set("person.alex", "home")
    result = await start(hass, server, TOKEN)
    hass.config_entries.flow.async_abort(result["flow_id"])
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(server.calls("DELETE", f"{API}/tokens/self")) == 1


async def test_closing_while_waiting(hass: HomeAssistant, server: Any) -> None:
    server.answer("POST", f"{API}/device-link/start", 200, {**START, "interval": 30})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], SUBMIT)
    hass.config_entries.flow.async_abort(result["flow_id"])
    await asyncio.sleep(0)
    assert not server.calls("POST", f"{API}/device-link/token")


@pytest.mark.parametrize(
    ("error", "reason"),
    [("access_denied", "access_denied"), ("something_new", "cannot_connect")],
)
async def test_refused(
    hass: HomeAssistant, server: Any, error: str, reason: str
) -> None:
    result = await start(hass, server, {"error": error})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == reason


async def test_expired_then_new_code(hass: HomeAssistant, server: Any) -> None:
    result = await start(hass, server, {"error": "expired_token"}, TOKEN)
    assert result["step_id"] == "link_expired"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    result = await settle(hass, result["flow_id"])
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_server_down_then_up(hass: HomeAssistant, server: Any) -> None:
    server.answer("POST", f"{API}/device-link/start", 503)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], SUBMIT)
    assert result["errors"] == {"base": "cannot_connect"}


async def test_already_configured(
    hass: HomeAssistant, server: Any, loaded: Any
) -> None:
    result = await start(hass, server, TOKEN)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert result["reason"] == "already_configured"
    assert len(server.calls("DELETE", f"{API}/tokens/self")) == 1
    assert server.headers[-1]["Authorization"] == "Bearer new-token"


@pytest.mark.parametrize("source", ["reauth", "reconfigure"])
@pytest.mark.parametrize("same", [True, False])
async def test_connect_again(
    hass: HomeAssistant, server: Any, loaded: Any, source: str, same: bool
) -> None:
    user = {"user_id": USER_ID if same else "other"}
    server.answer("POST", f"{API}/device-link/start", 200, START)
    server.answer("POST", f"{API}/device-link/token", 200, {**TOKEN, "user": user})
    result = await (
        loaded.start_reauth_flow(hass)
        if source == "reauth"
        else loaded.start_reconfigure_flow(hass)
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    result = await settle(hass, result["flow_id"])
    await hass.async_block_till_done(wait_background_tasks=True)
    assert result["reason"] == (f"{source}_successful" if same else "wrong_account")
    assert loaded.data["token"] == ("new-token" if same else OLD_TOKEN)
    assert len(loaded.subentries) == 2
    revoked = [
        headers["Authorization"]
        for headers, (method, _, _) in zip(server.headers, server.requests, strict=True)
        if method == "DELETE"
    ]
    assert revoked == [f"Bearer {OLD_TOKEN if same else 'new-token'}"]


async def test_options(hass: HomeAssistant, server: Any, loaded: Any) -> None:
    result = await hass.config_entries.options.async_init(loaded.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "show": "created",
            "keep_hours": "48",
            "voter_names": "full",
            "close_when_voted": False,
            "closing_soon_minutes": "60",
            "min_poll_seconds": 300,
        },
    )
    await hass.async_block_till_done()
    assert loaded.options["keep_hours"] == 48
    assert set(loaded.runtime_data.picks) == {server.pick["id"]}
    assert loaded.runtime_data.update_interval.total_seconds() >= 270


async def test_add_voter(hass: HomeAssistant, server: Any, loaded: Any) -> None:
    hass.states.async_set("person.kim", "home", {"friendly_name": "Kim"})

    async def init() -> dict[str, Any]:
        return await hass.config_entries.subentries.async_init(
            (loaded.entry_id, "voter"), context={"source": SOURCE_USER}
        )

    configure = hass.config_entries.subentries.async_configure
    result = await init()
    result = await configure(
        result["flow_id"],
        {"person": "person.kim", "display_name": "x" * 51, "is_account_holder": True},
    )
    assert result["errors"] == {
        "display_name": "name_too_long",
        "is_account_holder": "account_holder_exists",
    }
    result = await configure(
        result["flow_id"], {"person": "person.kim", "is_account_holder": False}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Kim"
    waiting = hass.states.get(
        "sensor.list_or_pick_alex_dinner_tonight_votes"
    ).attributes
    assert "person.kim" in waiting["household_waiting"]

    result = await init()
    result = await configure(
        result["flow_id"], {"person": "person.kim", "is_account_holder": False}
    )
    assert result["errors"] == {"person": "already_added"}


async def test_change_voter(hass: HomeAssistant, server: Any, loaded: Any) -> None:
    sam = next(s for s in loaded.subentries.values() if s.title == "Sam")
    result = await loaded.start_subentry_reconfigure_flow(hass, sam.subentry_id)
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"display_name": "Sammy", "is_account_holder": False}
    )
    await hass.async_block_till_done()
    assert result["reason"] == "reconfigure_successful"
    sam = loaded.subentries[sam.subentry_id]
    assert sam.title == "Sammy"
    assert sam.data["voter_key"] == "key-sam"
