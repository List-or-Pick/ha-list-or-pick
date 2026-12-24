"""Work out what happened between two looks at the account."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from .pylistorpick import Pick
from .pylistorpick.models import COMPLETED, GROUP, TIE_PENDING
from .util import picked_by
from .voters import HouseholdVoter, everyone_voted

PICK_STARTED = "pick_started"
VOTE_CAST = "vote_cast"
EVERYONE_VOTED = "everyone_voted"
CLOSING_SOON = "closing_soon"
TIE = "tie"
WINNER = "winner"
CLOSED_NO_WINNER = "closed_no_winner"

EVENT_TYPES = [
    PICK_STARTED,
    VOTE_CAST,
    EVERYONE_VOTED,
    CLOSING_SOON,
    TIE,
    WINNER,
    CLOSED_NO_WINNER,
]


@dataclass(frozen=True, slots=True)
class Activity:
    """Something that happened to a pick."""

    type: str
    pick: Pick
    data: dict[str, Any] = field(default_factory=dict)


class ActivityTracker:
    """Compare each look at the picks with the one before.

    The first look only sets the baseline, so restarting Home Assistant never
    announces a winner again.
    """

    def __init__(self) -> None:
        """Start without a baseline."""
        self._previous: dict[str, Pick] | None = None
        self._previous_at: datetime | None = None
        self._reminded: set[str] = set()
        self._complete: set[str] = set()

    def update(
        self,
        picks: list[Pick],
        voters: list[HouseholdVoter],
        closing_soon: timedelta,
        now: datetime,
    ) -> list[Activity]:
        """Return what happened since the last call."""
        activities: list[Activity] = []
        for pick in picks:
            if self._previous is not None:
                activities += self._changes(self._previous.get(pick.id), pick)

            if pick.picker_mode == GROUP and everyone_voted(voters, pick):
                if (
                    pick.id not in self._complete
                    and self._previous is not None
                    and pick.is_open
                ):
                    activities.append(Activity(EVERYONE_VOTED, pick))
                self._complete.add(pick.id)
            else:
                self._complete.discard(pick.id)

            if (
                pick.status == "ACTIVE"
                and pick.due_date
                and now < pick.due_date <= now + closing_soon
            ):
                # A pick that starts inside the window needs no reminder
                if pick.id not in self._reminded and self._was_open(pick):
                    activities.append(Activity(CLOSING_SOON, pick))
                self._reminded.add(pick.id)
            else:
                # Extending the deadline earns another reminder
                self._reminded.discard(pick.id)

        ids = {pick.id for pick in picks}
        self._reminded &= ids
        self._complete &= ids
        self._previous = {pick.id: pick for pick in picks}
        self._previous_at = now
        return activities

    def _was_open(self, pick: Pick) -> bool:
        return self._previous is not None and pick.id in self._previous

    def _changes(self, before: Pick | None, pick: Pick) -> list[Activity]:
        """Return what changed on one pick."""
        activities: list[Activity] = []
        if before is None:
            if pick.is_open:
                activities.append(Activity(PICK_STARTED, pick))
            elif not self._decided_since_last_look(pick):
                # An old pick that came back into view
                return []
        votes_before = before.votes.total if before else 0
        if pick.votes.total > votes_before:
            activities.append(
                Activity(
                    VOTE_CAST,
                    pick,
                    {
                        "new_votes": pick.votes.total - votes_before,
                        "total_votes": pick.votes.total,
                    },
                )
            )
        if before is None or before.status != pick.status:
            if pick.status == TIE_PENDING:
                activities.append(Activity(TIE, pick))
            elif pick.status == COMPLETED:
                if winner := pick.winner:
                    activities.append(
                        Activity(
                            WINNER,
                            pick,
                            {"winner": winner.name, "picked_by": picked_by(pick)},
                        )
                    )
                else:
                    activities.append(Activity(CLOSED_NO_WINNER, pick))
        return activities

    def _decided_since_last_look(self, pick: Pick) -> bool:
        return bool(
            self._previous_at
            and pick.completed_at
            and pick.completed_at > self._previous_at
        )
