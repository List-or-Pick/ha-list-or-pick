"""Actions."""

from datetime import timedelta
from typing import Any

import probatio as vol
import pytest
from pytest_homeassistant_custom_component.common import MockUser

from custom_components.list_or_pick.const import DOMAIN
from custom_components.list_or_pick.pylistorpick import ListOrPickClient
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import (
    HomeAssistantError,
    ServiceValidationError,
    Unauthorized,
)
from homeassistant.helpers import device_registry as dr

from .conftest import API, GROUP_ID, SINGLE_ID, USER_ID

HOUSEHOLD = f"{API}/picks/{GROUP_ID}/household-votes"
NEW_ID = "11111111-2222-3333-4444-555555555555"


@pytest.fixture
def call(hass: HomeAssistant, loaded: Any) -> Any:
    async def _call(
        name: str, *, response: bool = False, user: str | None = None, **data: Any
    ) -> Any:
        return await hass.services.async_call(
            DOMAIN,
            name,
            data,
            blocking=True,
            return_response=response,
            context=Context(user_id=user),
        )

    return _call


async def test_create(server: Any, call: Any) -> None:
    server.answer("POST", "/api/lists", 201, {"listId": NEW_ID, "shareCode": "ABC"})
    result = await call(
        "create_pick",
        response=True,
        title="Dinner",
        options=["Tacos", "Ramen"],
        closes_in={"hours": 2},
        description="Hungry",
    )
    assert result == {
        "list_id": NEW_ID,
        "share_url": f"https://listorpick.com/pick/{NEW_ID}",
        "lists_left": 2,
    }
    body = server.calls("POST", "/api/lists")[0]
    assert body["pickerMode"] == "GROUP"
    assert body["listType"] == "FREEFORM"
    assert body["description"] == "Hungry"
    assert [body["itemNames"][i] for i in body["itemIds"]] == ["Tacos", "Ramen"]
    assert body["dueDate"].endswith("+00:00")


@pytest.mark.parametrize(
    ("data", "key"),
    [
        ({"options": ["Only"]}, "wrong_number_of_options"),
        ({"options": ["Tacos", "tacos"]}, "duplicate_options"),
        ({"mode": "random"}, "unknown_mode"),
        ({"closes_in": None}, "closing_time_required"),
        ({"closes_in": None, "closes_at": "2020-01-01 10:00"}, "closes_in_past"),
    ],
)
async def test_create_invalid(
    server: Any, call: Any, data: dict[str, Any], key: str
) -> None:
    valid = {"title": "Dinner", "options": ["A", "B"], "closes_in": timedelta(hours=1)}
    merged = {k: v for k, v in (valid | data).items() if v is not None}
    with pytest.raises(ServiceValidationError) as err:
        await call("create_pick", **merged)
    assert err.value.translation_key == key
    assert not server.calls("POST", "/api/lists")


async def test_quota(server: Any, call: Any) -> None:
    server.answer(
        "POST",
        "/api/lists",
        403,
        {
            "message": "Limit",
            "reason": "MONTHLY_LIMIT_REACHED",
            "monthlyLimit": 3,
            "resetsAt": "2030-02-01T12:00:00Z",
        },
    )
    with pytest.raises(ServiceValidationError) as err:
        await call("create_pick", title="A", options=["A", "B"], mode="single")
    assert "3 free lists on Alex's account" in str(err.value)
    assert "February 1" in str(err.value)


async def test_vote(hass: HomeAssistant, server: Any, loaded: Any, call: Any) -> None:
    await call("vote", pick="tonight", option="ramen")
    await call("vote", pick=GROUP_ID, option="3", voter="person.alex")
    device = dr.async_get(hass).async_get_child_device_by_identifier(
        (DOMAIN, f"{USER_ID}_{GROUP_ID}"), loaded.entry_id
    )
    await call("vote", pick=device.id, option="a")
    votes = server.calls("POST", f"/api/lists/{GROUP_ID}/vote")
    assert votes == [{"itemId": "b"}, {"itemId": "c"}, {"itemId": "a"}]


async def test_household_vote(server: Any, call: Any) -> None:
    link = f"https://listorpick.com/pick/{GROUP_ID}/?utm_source=x"
    await call("vote", pick=link, option="Tacos", voter="person.sam")
    assert server.calls("POST", HOUSEHOLD) == [
        {"itemId": "a", "voterKey": "key-sam", "voterName": "Sam"}
    ]


async def test_vote_refused(server: Any, call: Any, refresh: Any) -> None:
    async def refused(key: str, **data: Any) -> None:
        with pytest.raises(ServiceValidationError) as err:
            await call("vote", **data)
        assert err.value.translation_key == key

    pick = {"pick": GROUP_ID}
    await refused("option_not_found", **pick, option="Sushi")
    await refused("option_not_found", **pick, option="4")
    await refused("voter_not_found", **pick, option="1", voter="person.kim")
    await refused("pick_not_found", pick="nope", option="1")
    await refused(
        "household_cannot_vote", pick=SINGLE_ID, option="m1", voter="person.sam"
    )
    await refused("invalid_vote_action", vote_action="LOP_VOTE:x:y:z")
    await refused("invalid_vote_action", vote_action="OTHER")
    server.answer("POST", HOUSEHOLD, 409, {"message": "Already voted"})
    await refused("refused", **pick, option="1", voter="person.sam")

    server.pick["votes"]["household"] = [{"voterKey": "key-sam", "voterName": "Sam"}]
    server.pick["canVote"] = False
    await refresh()
    await refused("already_voted", **pick, option="1", voter="person.sam")
    await refused("cannot_vote", **pick, option="1")
    with pytest.raises(vol.Invalid):
        await call("vote", pick="tonight")


async def test_vote_requests(server: Any, call: Any, refresh: Any) -> None:
    result = await call("get_vote_requests", response=True, pick="tonight")
    assert result["list_id"] == GROUP_ID
    alex, sam = result["requests"]
    assert alex["notify_action"] is None
    assert sam["notify_action"] == "notify.mobile_app_sam"
    assert sam["message"] == "Tacos / Ramen / Pizza"
    assert "utm_medium=notification#vl1." in sam["data"]["url"]
    # The account holder is signed in, so theirs opens the app
    assert f"/pick/{GROUP_ID}?" in alex["data"]["url"]
    actions = sam["data"]["actions"]
    assert [action["title"] for action in actions] == ["Tacos", "Ramen", "Pizza"]

    # Pressing a button votes for the right person
    await call("vote", vote_action=actions[1]["action"])
    assert server.calls("POST", HOUSEHOLD)[0]["voterKey"] == "key-sam"
    assert server.calls("POST", HOUSEHOLD)[0]["itemId"] == "b"
    await call("vote", vote_action=alex["data"]["actions"][0]["action"])
    assert server.calls("POST", f"/api/lists/{GROUP_ID}/vote") == [{"itemId": "a"}]

    server.picks.pop(0)
    await refresh()
    with pytest.raises(ServiceValidationError) as err:
        await call("vote", vote_action=actions[1]["action"])
    assert err.value.translation_key == "pick_not_found"


async def test_get_picks(loaded: Any, call: Any) -> None:
    result = await call("get_picks", response=True, config_entry_id=loaded.entry_id)
    dinner, movie = result["picks"]
    assert result["accounts"][0]["lists_left"] == 2
    assert "qr_image" not in dinner
    assert dinner["options"][0]["image_url"].endswith("/api/photo/a")
    assert dinner["options"][0]["votes"] is None
    # The card names whoever made a list that isn't this account's
    assert (dinner["my_role"], dinner["creator_name"]) == ("creator", None)
    assert (movie["my_role"], movie["creator_name"]) == ("recipient", "Beth")
    # Servers that don't send it never close a list early
    assert dinner["close_when_all_voted"] is False
    assert movie["close_when_all_voted"] is True
    assert [(v["name"], v["can_vote"]) for v in movie["household"]] == [
        ("Alex", True),
        ("Sam", False),
    ]


async def test_get_picks_with_qr(call: Any) -> None:
    result = await call("get_picks", response=True, include_qr=True)
    assert result["picks"][0]["qr_image"].startswith("data:image/svg+xml")
    assert result["accounts"][0]["start_qr_image"].startswith("data:image/svg+xml")
    assert all("qr_image" in voter for voter in result["picks"][0]["household"])


async def test_personal_links(server: Any, call: Any, refresh: Any) -> None:
    async def links(pick: int = 0) -> list[str | None]:
        result = await call("get_picks", response=True)
        return [voter["vote_url"] for voter in result["picks"][pick]["household"]]

    alex, sam = await links()
    assert alex
    assert sam
    assert ".owner." in alex
    assert ".key-sam." in sam
    assert f"/vote/{GROUP_ID}?utm_source=home_assistant&utm_medium=card#vl1." in sam
    # One vote decides a SINGLE pick, so that takes signing in
    assert await links(1) == [None, None]

    # Someone who voted doesn't need one
    server.pick["votes"]["household"] = [{"voterKey": "key-sam", "voterName": "Sam"}]
    await refresh()
    assert (await links())[1] is None

    # A server that doesn't know them would count each as another guest
    server.features = ["household_votes"]
    await refresh()
    assert await links() == [None, None]


def test_link_signature() -> None:
    """The same example is in the server's tests, so the two sides can't drift apart."""
    client = ListOrPickClient(
        None,  # type: ignore[arg-type]
        "",
        "lop_it_live_00112233445566778899aabbccddeeff_test-secret",
        user_agent="",
    )
    assert client.voter_link_token(
        "6f1c1c3e-0000-4000-8000-000000000001",
        "0123456789abcdef0123456789abcdef",
        "Zoë",
    ) == (
        "vl1.ABEiM0RVZneImaq7zN3u_w.0123456789abcdef0123456789abcdef"
        ".Wm_Dqw.JfwGmSjARc9Aqhd3wv2EDg"
    )


async def test_close(hass: HomeAssistant, server: Any, call: Any, refresh: Any) -> None:
    await call("close", pick="tonight", option="Tacos")
    path = f"/api/lists/{GROUP_ID}"
    assert server.calls("POST", f"{path}/close") == [{"selectedItemId": "a"}]
    server.pick.update(status="TIE_PENDING", canClose=False, canResolveTie=True)
    await refresh()
    await call("close", pick="tonight", option="Ramen")
    assert server.calls("POST", f"{path}/resolve-tie") == [{"selectedItemId": "b"}]
    with pytest.raises(ServiceValidationError):
        await call("close", pick=SINGLE_ID, option="m1")


async def test_only_admins(
    hass: HomeAssistant,
    server: Any,
    call: Any,
    hass_admin_user: MockUser,
    hass_read_only_user: MockUser,
) -> None:
    for user in (hass_read_only_user.id, "deleted"):
        with pytest.raises(Unauthorized):
            await call("delete_pick", pick=GROUP_ID, user=user)
        with pytest.raises(Unauthorized):
            await call("close", pick=GROUP_ID, option="1", user=user)
    await call("delete_pick", pick=GROUP_ID, user=hass_admin_user.id)
    assert len(server.calls("DELETE", f"/api/lists/{GROUP_ID}")) == 1
    with pytest.raises(ServiceValidationError):
        await call("delete_pick", pick=SINGLE_ID)


async def test_extend_and_remind(server: Any, call: Any) -> None:
    await call("extend", pick="tonight", closes_at="2030-03-01T10:00:00+01:00")
    path = f"/api/lists/{GROUP_ID}/due-date"
    assert server.calls("PUT", path) == [{"dueDate": "2030-03-01T09:00:00+00:00"}]
    with pytest.raises(ServiceValidationError):
        await call("extend", pick=SINGLE_ID, closes_in={"hours": 1})
    with pytest.raises(vol.Invalid):
        await call("extend", pick="tonight")
    await call("remind", pick=SINGLE_ID)
    assert len(server.calls("POST", f"/api/lists/{SINGLE_ID}/remind")) == 1


@pytest.mark.parametrize(
    ("link", "path"),
    [
        (f"https://listorpick.com/pick/{NEW_ID}?a=b", f"/api/lists/{NEW_ID}"),
        (f"https://listorpick.com/list/{NEW_ID}", f"/api/lists/{NEW_ID}"),
        (NEW_ID, f"/api/lists/{NEW_ID}"),
        ("https://listorpick.com/pick/share/ABC123", "/api/lists/share/ABC123"),
        ("ABC123", "/api/lists/share/ABC123"),
    ],
)
async def test_shared(server: Any, call: Any, link: str, path: str) -> None:
    server.answer("GET", path, 200, {"listId": NEW_ID})
    result = await call("track_shared_pick", response=True, link=link)
    assert result == {"list_id": NEW_ID}


async def test_shared_invalid(call: Any) -> None:
    with pytest.raises(ServiceValidationError):
        await call("track_shared_pick", link="https://example.com/about")


async def test_nothing_tonight(server: Any, call: Any, refresh: Any) -> None:
    server.picks.clear()
    await refresh()
    with pytest.raises(ServiceValidationError) as err:
        await call("remind", pick="tonight")
    assert err.value.translation_key == "no_pick"


async def test_disconnected(hass: HomeAssistant, server: Any, call: Any) -> None:
    server.answer("POST", f"/api/lists/{GROUP_ID}/vote", 401)
    with pytest.raises(HomeAssistantError):
        await call("vote", pick="tonight", option="1")
    await hass.async_block_till_done()
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == ["reauth"]
