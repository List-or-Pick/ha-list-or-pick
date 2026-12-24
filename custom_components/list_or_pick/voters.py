"""People at home who can vote."""

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry

from .const import (
    CONF_DISPLAY_NAME,
    CONF_IS_ACCOUNT_HOLDER,
    CONF_NOTIFY_ACTION,
    CONF_PERSON,
    CONF_TABLET_VOTING,
    CONF_VOTER_KEY,
    SUBENTRY_VOTER,
)
from .pylistorpick import Pick


@dataclass(frozen=True, slots=True)
class HouseholdVoter:
    """Someone at home who can vote. The account holder votes with the account."""

    id: str
    person: str
    name: str
    is_account_holder: bool
    notify_action: str | None
    key: str
    tablet_voting: bool

    def has_voted(self, pick: Pick) -> bool:
        """Return whether they voted on a pick."""
        if self.is_account_holder:
            return pick.votes.has_voted
        return any(vote.voter_key == self.key for vote in pick.votes.household)

    def can_vote(self, pick: Pick) -> bool:
        """Return whether they can still vote on a pick."""
        if self.has_voted(pick):
            return False
        return (
            pick.can_vote if self.is_account_holder else pick.can_cast_household_votes
        )

    def option_id(self, pick: Pick) -> str | None:
        """Return what they voted for, if the server shows it."""
        if self.is_account_holder:
            return pick.votes.my_vote
        return next(
            (
                vote.option_id
                for vote in pick.votes.household
                if vote.voter_key == self.key
            ),
            None,
        )


def household(entry: ConfigEntry) -> list[HouseholdVoter]:
    """Return the people set up on an account."""
    return [
        HouseholdVoter(
            id=subentry.subentry_id,
            person=subentry.data[CONF_PERSON],
            name=subentry.data[CONF_DISPLAY_NAME],
            is_account_holder=subentry.data[CONF_IS_ACCOUNT_HOLDER],
            notify_action=subentry.data.get(CONF_NOTIFY_ACTION),
            key=subentry.data[CONF_VOTER_KEY],
            tablet_voting=subentry.data.get(CONF_TABLET_VOTING, True),
        )
        for subentry in entry.subentries.values()
        if subentry.subentry_type == SUBENTRY_VOTER
    ]


def everyone_voted(voters: list[HouseholdVoter], pick: Pick) -> bool:
    """Return whether everyone at home voted on a pick they could vote on."""
    return bool(voters) and all(voter.has_voted(pick) for voter in voters)
