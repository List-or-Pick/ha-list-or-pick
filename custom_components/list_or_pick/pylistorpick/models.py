"""What the server returns.

Server enums (type, picker mode, status, who decided) stay plain strings, so a new
value on the server never breaks an installed version.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Self
from urllib.parse import urljoin

type Json = dict[str, Any]

ACTIVE = "ACTIVE"
TIE_PENDING = "TIE_PENDING"
COMPLETED = "COMPLETED"
GROUP = "GROUP"


def parse_time(value: str | None) -> datetime | None:
    """Parse a server timestamp."""
    return datetime.fromisoformat(value) if value else None


@dataclass(frozen=True, slots=True)
class LinkedAccount:
    """The result of an approved device link."""

    access_token: str
    user_id: str
    display_name: str | None


@dataclass(frozen=True, slots=True)
class Account:
    """The connected account and its limits. Limits are None when unlimited."""

    user_id: str
    display_name: str | None
    tier: str | None
    monthly_limit: int | None
    used: int
    remaining: int | None
    resets_at: datetime | None
    unread_notifications: int

    @classmethod
    def from_json(cls, data: Json) -> Self:
        """Build from the server's JSON."""
        return cls(
            user_id=data["userId"],
            display_name=data.get("displayName"),
            tier=data.get("tier"),
            monthly_limit=data.get("monthlyLimit"),
            used=data.get("used", 0),
            remaining=data.get("remaining"),
            resets_at=parse_time(data.get("resetsAt")),
            unread_notifications=data.get("unreadNotifications", 0),
        )


@dataclass(frozen=True, slots=True)
class Capabilities:
    """What the server accepts for new picks."""

    picker_modes: tuple[str, ...]
    min_options: int
    max_options: int
    features: tuple[str, ...]

    @classmethod
    def from_json(cls, data: Json) -> Self:
        """Build from the server's JSON."""
        return cls(
            picker_modes=tuple(data.get("pickerModes", ())),
            min_options=data.get("minOptions", 2),
            max_options=data.get("maxOptions", 3),
            features=tuple(data.get("features", ())),
        )


@dataclass(frozen=True, slots=True)
class Option:
    """One thing to choose."""

    id: str
    name: str
    image_url: str | None


@dataclass(frozen=True, slots=True)
class Voter:
    """Someone who voted."""

    display_name: str | None
    is_guest: bool


@dataclass(frozen=True, slots=True)
class HouseholdVote:
    """A vote cast from this home. The option is None while votes are hidden."""

    voter_key: str
    voter_name: str
    option_id: str | None


@dataclass(frozen=True, slots=True)
class Votes:
    """Votes on a pick. Counts are None while votes are hidden."""

    total: int
    show_results: bool
    has_voted: bool
    my_vote: str | None
    counts: dict[str, int] | None
    voters: tuple[Voter, ...]
    household: tuple[HouseholdVote, ...]

    @classmethod
    def from_json(cls, data: Json) -> Self:
        """Build from the server's JSON."""
        counts = data.get("counts")
        return cls(
            total=data.get("total", 0),
            show_results=data.get("showResults", False),
            has_voted=data.get("hasVoted", False),
            my_vote=data.get("myVote"),
            counts=None
            if counts is None
            else {count["optionId"]: count["count"] for count in counts},
            voters=tuple(
                Voter(voter.get("displayName"), voter.get("isGuest", False))
                for voter in data.get("voters") or ()
            ),
            household=tuple(
                HouseholdVote(
                    vote["voterKey"], vote.get("voterName", ""), vote.get("optionId")
                )
                for vote in data.get("household") or ()
            ),
        )


@dataclass(frozen=True, slots=True)
class Pick:
    """A list that people vote on."""

    id: str
    title: str
    type: str
    picker_mode: str
    status: str
    options: tuple[Option, ...]
    selected_option_id: str | None
    winner_picked_by: str | None
    requires_tie_break: bool
    due_date: datetime | None
    close_when_all_voted: bool
    expires_at: datetime | None
    created_at: datetime | None
    completed_at: datetime | None
    share_url: str
    my_role: str | None
    creator_name: str | None
    can_vote: bool
    can_cast_household_votes: bool
    can_close: bool
    can_resolve_tie: bool
    can_extend: bool
    can_delete: bool
    can_remind: bool
    remind_available_at: datetime | None
    votes: Votes

    @property
    def is_open(self) -> bool:
        """Return whether the pick still has to be decided."""
        return self.status in (ACTIVE, TIE_PENDING)

    @property
    def winner(self) -> Option | None:
        """Return the winning option."""
        return self.option(self.selected_option_id)

    def option(self, option_id: str | None) -> Option | None:
        """Return an option by its id."""
        return next((option for option in self.options if option.id == option_id), None)

    @classmethod
    def from_json(cls, data: Json, base_url: str) -> Self:
        """Build from the server's JSON."""
        return cls(
            id=data["id"],
            title=data["title"],
            type=data.get("type", ""),
            picker_mode=data.get("pickerMode", ""),
            status=data.get("status", ""),
            options=tuple(
                Option(
                    option["id"],
                    option.get("name") or option["id"],
                    urljoin(base_url, url) if (url := option.get("imageUrl")) else None,
                )
                for option in data.get("options", ())
            ),
            selected_option_id=data.get("selectedOptionId"),
            winner_picked_by=data.get("winnerPickedBy"),
            requires_tie_break=data.get("requiresTieBreak", False),
            due_date=parse_time(data.get("dueDate")),
            close_when_all_voted=data.get("closeWhenAllVoted", False),
            expires_at=parse_time(data.get("expiresAt")),
            created_at=parse_time(data.get("createdAt")),
            completed_at=parse_time(data.get("completedAt")),
            share_url=data["shareUrl"],
            my_role=data.get("myRole"),
            creator_name=(data.get("creator") or {}).get("displayName"),
            can_vote=data.get("canVote", False),
            can_cast_household_votes=data.get("canCastHouseholdVotes", False),
            can_close=data.get("canClose", False),
            can_resolve_tie=data.get("canResolveTie", False),
            can_extend=data.get("canExtend", False),
            can_delete=data.get("canDelete", False),
            can_remind=data.get("canRemind", False),
            remind_available_at=parse_time(data.get("remindAvailableAt")),
            votes=Votes.from_json(data.get("votes") or {}),
        )


@dataclass(frozen=True, slots=True)
class Snapshot:
    """Everything about an account in one response."""

    account: Account
    capabilities: Capabilities
    picks: tuple[Pick, ...]
    recommended_poll_seconds: int

    @classmethod
    def from_json(cls, data: Json, base_url: str) -> Self:
        """Build from the server's JSON."""
        return cls(
            account=Account.from_json(data["account"]),
            capabilities=Capabilities.from_json(data.get("capabilities") or {}),
            picks=tuple(
                Pick.from_json(pick, base_url) for pick in data.get("picks", ())
            ),
            recommended_poll_seconds=(data.get("poll") or {}).get(
                "recommendedSeconds", 300
            ),
        )


@dataclass(frozen=True, slots=True)
class CreatedPick:
    """A pick that was just created."""

    id: str
    share_code: str | None
    options: tuple[Option, ...]
    due_date: datetime | None
