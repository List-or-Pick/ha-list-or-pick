"""Selects."""

from typing import override

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .actions import async_run
from .coordinator import ListOrPickConfigEntry
from .entity import PickEntity, async_add_pick_entities
from .pylistorpick import Pick

PARALLEL_UPDATES = 1

MY_VOTE = SelectEntityDescription(key="my_vote", translation_key="my_vote")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ListOrPickConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the selects."""
    async_add_pick_entities(
        entry,
        async_add_entities,
        lambda pick: [MyVoteSelect(entry.runtime_data, pick, MY_VOTE)],
    )


def option_labels(pick: Pick) -> dict[str, str]:
    """Return option ids by label. Options that share a name get a number."""
    labels: dict[str, str] = {}
    for number, option in enumerate(pick.options, 1):
        label = f"{option.name} ({number})" if option.name in labels else option.name
        labels[label] = option.id
    return labels


class MyVoteSelect(PickEntity, SelectEntity):
    """Votes as the account holder. Votes are final, so it goes away afterwards."""

    @property
    @override
    def available(self) -> bool:
        return super().available and self.pick.can_vote

    @property
    @override
    def options(self) -> list[str]:
        return list(option_labels(self.pick))

    @property
    @override
    def current_option(self) -> str | None:
        return None

    @override
    async def async_select_option(self, option: str) -> None:
        pick = self.pick
        await async_run(
            self.coordinator,
            self.coordinator.client.vote(pick.id, option_labels(pick)[option]),
        )
