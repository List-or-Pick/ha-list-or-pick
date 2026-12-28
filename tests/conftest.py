"""A stand-in for the server, and an account connected to it."""

from collections.abc import Callable, Generator
from copy import deepcopy
from typing import Any
from unittest.mock import patch

from aiohttp import web
from aiohttp.test_utils import TestServer
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.list_or_pick.const import DOMAIN
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant

API = "/api/integrations/v1"
USER_ID = "user-1"
TOKEN = "lop_it_live_00112233445566778899aabbccddeeff_secret_with-odd_chars"
GROUP_ID = "b71a4712-84c0-4b4d-acfa-79282d0b0bce"
SINGLE_ID = "0d9c1c52-2f0c-43a5-a3a0-4c33b1f5a0aa"

ACCOUNT = {
    "userId": USER_ID,
    "displayName": "Alex",
    "tier": "FREE",
    "monthlyLimit": 3,
    "used": 1,
    "remaining": 2,
    "resetsAt": "2030-02-01T12:00:00Z",
    "unreadNotifications": 4,
}
GROUP_PICK = {
    "id": GROUP_ID,
    "title": "Dinner tonight?",
    "type": "FREEFORM",
    "pickerMode": "GROUP",
    "status": "ACTIVE",
    "options": [
        {"id": "a", "name": "Tacos", "imageUrl": "/api/photo/a"},
        {"id": "b", "name": "Ramen"},
        {"id": "c", "name": "Pizza"},
    ],
    "requiresTieBreak": False,
    "dueDate": "2030-01-05T18:00:00Z",
    "expiresAt": "2030-02-05T18:00:00Z",
    "createdAt": "2026-01-05T18:00:00Z",
    "shareUrl": f"https://listorpick.com/pick/{GROUP_ID}",
    "myRole": "creator",
    "canVote": True,
    "canCastHouseholdVotes": True,
    "canClose": True,
    "canExtend": True,
    "canDelete": True,
    "canRemind": False,
    "votes": {
        "total": 0,
        "showResults": False,
        "hasVoted": False,
        "voters": [],
        "household": [],
    },
}
SINGLE_PICK = {
    "id": SINGLE_ID,
    "title": "Movie",
    "type": "MOVIES_TV",
    "pickerMode": "SINGLE",
    "status": "ACTIVE",
    "options": [{"id": "m1", "name": "Up"}, {"id": "m2", "name": "Up"}],
    "shareUrl": f"https://listorpick.com/pick/{SINGLE_ID}",
    "myRole": "recipient",
    "creator": {"userId": "beth", "displayName": "Beth"},
    "closeWhenAllVoted": True,
    "canVote": True,
    "canRemind": True,
    "votes": {"total": 0, "showResults": False, "hasVoted": False},
}


class FakeServer:
    """Answers with what a test sets, and remembers what it was asked."""

    def __init__(self) -> None:
        self.account = deepcopy(ACCOUNT)
        self.features = ["household_votes", "voter_links"]
        self.picks: list[dict[str, Any]] = [
            deepcopy(GROUP_PICK),
            deepcopy(SINGLE_PICK),
        ]
        self.answers: dict[tuple[str, str], list[tuple[int, Any, dict[str, str]]]] = {}
        self.requests: list[tuple[str, str, Any]] = []
        self.headers: list[Any] = []

    def answer(
        self, method: str, path: str, status: int, body: Any = None, **headers: str
    ) -> None:
        """Queue an answer. The last one repeats."""
        self.answers.setdefault((method, path), []).append(
            (status, body, {k.replace("_", "-"): v for k, v in headers.items()})
        )

    def calls(self, method: str, path: str) -> list[Any]:
        """Return the bodies of the requests that were made."""
        return [body for m, p, body in self.requests if (m, p) == (method, path)]

    @property
    def pick(self) -> dict[str, Any]:
        """The group pick."""
        return self.picks[0]

    async def handle(self, request: web.Request) -> web.Response:
        body = await request.json() if request.can_read_body else None
        self.requests.append((request.method, request.path, body))
        self.headers.append(request.headers)
        if queue := self.answers.get((request.method, request.path)):
            status, answer, headers = queue.pop(0) if len(queue) > 1 else queue[0]
            if status == 204:
                return web.Response(status=204)
            return web.json_response(answer, status=status, headers=headers)
        if request.path == f"{API}/snapshot":
            snapshot = {
                "poll": {"recommendedSeconds": 60},
                "account": self.account,
                "capabilities": {
                    "pickerModes": ["SINGLE", "GROUP"],
                    "minOptions": 2,
                    "maxOptions": 3,
                    "features": self.features,
                },
                "picks": self.picks,
            }
            etag = f'"{abs(hash(repr(snapshot)))}"'
            if request.headers.get("If-None-Match") == etag:
                return web.Response(status=304)
            return web.json_response(snapshot, headers={"ETag": etag})
        if request.path == f"{API}/status":
            return web.json_response({"minSupportedVersion": "0.0.1"})
        return web.Response(status=204)


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations: None) -> None:
    """Load the integration from this repository."""


@pytest.fixture
async def server(hass: HomeAssistant, socket_enabled: None) -> Generator[FakeServer]:
    """Run the stand-in instead of the real server."""
    fake = FakeServer()
    app = web.Application()
    app.router.add_route("*", "/{path:.*}", fake.handle)
    test_server = TestServer(app)
    await test_server.start_server()
    url = str(test_server.make_url("")).rstrip("/")
    with patch.dict(
        "custom_components.list_or_pick.const.SERVERS",
        {"production": url, "test": url},
    ):
        yield fake
    await test_server.close()


def voter(
    name: str, *, holder: bool = False, notify: str | None = None
) -> ConfigSubentryData:
    """Return someone who votes at home."""
    data = {
        "person": f"person.{name.lower()}",
        "display_name": name,
        "is_account_holder": holder,
        "voter_key": f"key-{name.lower()}",
    }
    if notify:
        data["notify_action"] = notify
    return ConfigSubentryData(
        data=data, subentry_type="voter", title=name, unique_id=data["voter_key"]
    )


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    """An account with two people at home."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=USER_ID,
        title="List or Pick (Alex)",
        data={"token": TOKEN, "server": "production"},
        subentries_data=[
            voter("Alex", holder=True),
            voter("Sam", notify="notify.mobile_app_sam"),
        ],
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
async def loaded(
    hass: HomeAssistant, server: FakeServer, entry: MockConfigEntry
) -> MockConfigEntry:
    """An account that is up and running."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


@pytest.fixture
def refresh(hass: HomeAssistant, entry: MockConfigEntry) -> Callable[[], Any]:
    """Look at the server again."""

    async def _refresh() -> None:
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()

    return _refresh
