"""Binary sensors."""

from typing import override

from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.components.binary_sensor.const import BinarySensorDeviceClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import ListOrPickConfigEntry
from .entity import PickEntity, async_add_pick_entities

PARALLEL_UPDATES = 0

TIE = BinarySensorEntityDescription(
    key="tie", translation_key="tie", device_class=BinarySensorDeviceClass.PROBLEM
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ListOrPickConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensors."""
    async_add_pick_entities(
        entry,
        async_add_entities,
        lambda pick: [TieBinarySensor(entry.runtime_data, pick, TIE)],
    )


class TieBinarySensor(PickEntity, BinarySensorEntity):
    """Whether someone has to break a tie."""

    @property
    @override
    def is_on(self) -> bool:
        return self.pick.requires_tie_break
