"""HTTP client."""

import asyncio
import base64
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
import hashlib
import hmac
from http import HTTPStatus
from typing import Any
from urllib.parse import quote
import uuid

import aiohttp

from .exceptions import (
    ListOrPickAuthError,
    ListOrPickConnectionError,
    ListOrPickError,
    ListOrPickLinkDeniedError,
    ListOrPickLinkExpiredError,
    ListOrPickQuotaError,
    ListOrPickRateLimitError,
    ListOrPickRejectedError,
)
from .models import CreatedPick, LinkedAccount, Option, Snapshot, parse_time

TIMEOUT = aiohttp.ClientTimeout(total=20)
INTEGRATION = "/api/integrations/v1"
OWNER = "owner"


@dataclass(frozen=True, slots=True)
class DeviceLink:
    """A code waiting for someone to approve it."""

    device_code: str
    user_code: str
    verification_uri: str
    verification_uri_complete: str
    expires_in: int
    interval: int


@dataclass(frozen=True, slots=True)
class _Response:
    status: int
    body: Any
    etag: str | None


async def _request(
    session: aiohttp.ClientSession,
    method: str,
    url: str,
    *,
    headers: Mapping[str, str],
    json: Any = None,
    params: Mapping[str, str] | None = None,
) -> _Response:
    """Send a request and turn every failure into one of our errors."""
    try:
        async with session.request(
            method, url, headers=headers, json=json, params=params, timeout=TIMEOUT
        ) as response:
            body: Any = None
            if response.content_type == "application/json":
                body = await response.json()
            if response.status < HTTPStatus.BAD_REQUEST:
                return _Response(response.status, body, response.headers.get("ETag"))
            raise _error(response, body if isinstance(body, dict) else {})
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        raise ListOrPickConnectionError(str(err) or type(err).__name__) from err


def _error(response: aiohttp.ClientResponse, body: dict[str, Any]) -> ListOrPickError:
    """Return the error for a failed response."""
    status = response.status
    message = body.get("message") or body.get("error") or f"HTTP {status}"
    reason = body.get("reason")
    if status == HTTPStatus.UNAUTHORIZED:
        return ListOrPickAuthError(message)
    if status == HTTPStatus.TOO_MANY_REQUESTS:
        retry_after = response.headers.get("Retry-After", "")
        return ListOrPickRateLimitError(
            message, float(retry_after) if retry_after.isdigit() else None
        )
    if status >= HTTPStatus.INTERNAL_SERVER_ERROR:
        return ListOrPickConnectionError(message)
    if reason == "MONTHLY_LIMIT_REACHED":
        return ListOrPickQuotaError(
            message, body.get("monthlyLimit"), parse_time(body.get("resetsAt"))
        )
    return ListOrPickRejectedError(message, status, reason)


async def start_device_link(
    session: aiohttp.ClientSession,
    base_url: str,
    *,
    user_agent: str,
    client_version: str,
    instance_name: str | None,
) -> DeviceLink:
    """Ask for a code to show to the user."""
    response = await _request(
        session,
        "POST",
        f"{base_url}{INTEGRATION}/device-link/start",
        headers={"User-Agent": user_agent},
        json={
            "client": "home_assistant",
            "client_version": client_version[:40],
            "instance_name": (instance_name or "")[:60] or None,
        },
    )
    data = response.body
    return DeviceLink(
        device_code=data["device_code"],
        user_code=data["user_code"],
        verification_uri=data["verification_uri"],
        verification_uri_complete=data["verification_uri_complete"],
        expires_in=data["expires_in"],
        interval=data["interval"],
    )


async def poll_for_token(
    session: aiohttp.ClientSession,
    base_url: str,
    link: DeviceLink,
    *,
    user_agent: str,
) -> LinkedAccount:
    """Wait until the code is approved. Raises when it is denied or expires."""
    interval = link.interval
    deadline = asyncio.get_running_loop().time() + link.expires_in
    while asyncio.get_running_loop().time() < deadline:
        await asyncio.sleep(interval)
        try:
            response = await _request(
                session,
                "POST",
                f"{base_url}{INTEGRATION}/device-link/token",
                headers={"User-Agent": user_agent},
                json={"device_code": link.device_code},
            )
        except ListOrPickRateLimitError:
            interval += 5
            continue
        except ListOrPickConnectionError:
            continue
        except ListOrPickRejectedError as err:
            match str(err):
                case "authorization_pending":
                    continue
                case "slow_down":
                    interval += 5
                    continue
                case "access_denied":
                    raise ListOrPickLinkDeniedError from err
                case "expired_token" | "invalid_grant":
                    raise ListOrPickLinkExpiredError from err
                case _:
                    raise
        data = response.body
        return LinkedAccount(
            access_token=data["access_token"],
            user_id=data["user"]["user_id"],
            display_name=data["user"].get("display_name"),
        )
    raise ListOrPickLinkExpiredError


def _base64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode().rstrip("=")


class ListOrPickClient:
    """Calls for a connected account."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        base_url: str,
        token: str,
        *,
        user_agent: str,
    ) -> None:
        """Set up the client."""
        self._session = session
        self._base_url = base_url
        self._headers = {
            "Authorization": f"Bearer {token}",
            "User-Agent": user_agent,
        }
        self._token = token
        self._etag: str | None = None
        self._snapshot: Snapshot | None = None
        self._snapshot_hours: int | None = None

    async def _call(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> _Response:
        return await _request(
            self._session,
            method,
            f"{self._base_url}{path}",
            headers={**self._headers, **(headers or {})},
            json=json,
            params=params,
        )

    async def snapshot(self, completed_hours: int) -> Snapshot:
        """Return the account and its picks. Returns the same object if unchanged."""
        headers = {}
        if self._etag and self._snapshot and self._snapshot_hours == completed_hours:
            headers["If-None-Match"] = self._etag
        response = await self._call(
            "GET",
            f"{INTEGRATION}/snapshot",
            params={"completedSince": f"PT{completed_hours}H"},
            headers=headers,
        )
        if response.status == HTTPStatus.NOT_MODIFIED and self._snapshot:
            return self._snapshot
        try:
            snapshot = Snapshot.from_json(response.body, self._base_url)
        except (KeyError, TypeError, ValueError, AttributeError) as err:
            raise ListOrPickConnectionError(f"Unexpected response: {err!r}") from err
        self._snapshot = snapshot
        self._snapshot_hours = completed_hours
        self._etag = response.etag
        return snapshot

    async def min_supported_version(self) -> str | None:
        """Return the oldest integration version the server supports."""
        response = await self._call("GET", f"{INTEGRATION}/status")
        version: str | None = (response.body or {}).get("minSupportedVersion")
        return version

    def voter_link_token(self, pick_id: str, voter_key: str, voter_name: str) -> str:
        """Return the secret part of a voting link for one person and one pick.

        A vote made with it is the same vote as one cast here for that person. Use OWNER
        as the key for the account itself. The server checks the signature against this
        token, so disconnecting ends the links.
        """
        _, _, _, token_id, secret = self._token.split("_", 4)
        signature = hmac.digest(
            hashlib.sha256(secret.encode()).hexdigest().encode(),
            f"voter-link:v1:{pick_id}:{voter_key}:{voter_name}".encode(),
            "sha256",
        )[:16]
        return ".".join(
            (
                "vl1",
                _base64(bytes.fromhex(token_id)),
                voter_key,
                _base64(voter_name.encode()),
                _base64(signature),
            )
        )

    async def disconnect(self) -> None:
        """Revoke this token."""
        await self._call("DELETE", f"{INTEGRATION}/tokens/self")

    async def create_pick(
        self,
        title: str,
        options: Sequence[str],
        *,
        picker_mode: str,
        closes_at: datetime | None = None,
        description: str | None = None,
        show_votes_before_close: bool = False,
    ) -> CreatedPick:
        """Create a list of free-text options."""
        names = {f"ha-{uuid.uuid4()}": name for name in options}
        payload: dict[str, Any] = {
            "title": title,
            "listType": "FREEFORM",
            "itemIds": list(names),
            "itemNames": names,
            "pickerMode": picker_mode,
            "showVotesBeforeClose": show_votes_before_close,
        }
        if closes_at:
            payload["dueDate"] = closes_at.isoformat()
        if description:
            payload["description"] = description
        body = (await self._call("POST", "/api/lists", json=payload)).body
        return CreatedPick(
            id=body["listId"],
            share_code=body.get("shareCode"),
            options=tuple(Option(key, name, None) for key, name in names.items()),
            due_date=parse_time(body.get("dueDate")),
        )

    async def vote(self, pick_id: str, option_id: str) -> None:
        """Vote as the connected account."""
        await self._call(
            "POST",
            f"/api/lists/{quote(pick_id, safe='')}/vote",
            json={"itemId": option_id},
        )

    async def household_vote(
        self, pick_id: str, option_id: str, *, voter_key: str, voter_name: str
    ) -> None:
        """Vote for someone at home who has no account."""
        await self._call(
            "POST",
            f"{INTEGRATION}/picks/{quote(pick_id, safe='')}/household-votes",
            json={"itemId": option_id, "voterKey": voter_key, "voterName": voter_name},
        )

    async def close(self, pick_id: str, option_id: str, *, tie: bool) -> None:
        """Decide a pick now, or break its tie."""
        action = "resolve-tie" if tie else "close"
        await self._call(
            "POST",
            f"/api/lists/{quote(pick_id, safe='')}/{action}",
            json={"selectedItemId": option_id},
        )

    async def close_by_votes(self, pick_id: str, expected_votes: int) -> None:
        """End voting now and let the votes decide.

        The server refuses while it sees fewer votes than expected.
        """
        await self._call(
            "POST",
            f"{INTEGRATION}/picks/{quote(pick_id, safe='')}/close-by-votes",
            json={"expectedVotes": expected_votes},
        )

    async def extend(self, pick_id: str, closes_at: datetime) -> None:
        """Change when voting closes."""
        await self._call(
            "PUT",
            f"/api/lists/{quote(pick_id, safe='')}/due-date",
            json={"dueDate": closes_at.isoformat()},
        )

    async def remind(self, pick_id: str) -> None:
        """Remind the designated picker."""
        await self._call("POST", f"/api/lists/{quote(pick_id, safe='')}/remind")

    async def delete(self, pick_id: str) -> None:
        """Delete a pick."""
        await self._call("DELETE", f"/api/lists/{quote(pick_id, safe='')}")

    async def open_shared(self, *, pick_id: str | None, share_code: str | None) -> str:
        """Open a pick someone shared, which adds it to this account. Returns its id."""
        path = (
            f"/api/lists/share/{quote(share_code, safe='')}"
            if share_code
            else f"/api/lists/{quote(pick_id or '', safe='')}"
        )
        list_id: str = (await self._call("GET", path)).body["listId"]
        return list_id
