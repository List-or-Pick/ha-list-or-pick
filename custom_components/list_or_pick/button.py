"""Buttons."""

from typing import override

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .actions import async_run
from .coordinator import ListOrPickConfigEntry
from .entity import PickEntity, async_add_pick_entities

PARALLEL_UPDATES = 1

REMIND = ButtonEntityDescription(key="remind", translation_key="remind")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ListOrPickConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the buttons."""
    async_add_pick_entities(
        entry,
        async_add_entities,
        lambda pick: [RemindButton(entry.runtime_data, pick, REMIND)],
    )


class RemindButton(PickEntity, ButtonEntity):
    """Reminds the person who was asked to pick."""

    @property
    @override
    def available(self) -> bool:
        return super().available and self.pick.can_remind

    @override
    async def async_press(self) -> None:
        await async_run(self.coordinator, self.coordinator.client.remind(self.pick.id))
