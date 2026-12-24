"""Base entities."""

from collections.abc import Callable, Iterable
from typing import override

from homeassistant.core import callback
from homeassistant.helpers.device_registry import ChildDeviceInfo, DeviceInfo
from homeassistant.helpers.entity import Entity, EntityDescription
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_VOTER_NAMES, DOMAIN, NAMES_INITIAL
from .coordinator import ListOrPickConfigEntry, ListOrPickCoordinator
from .pylistorpick import Pick


class AccountEntity(CoordinatorEntity[ListOrPickCoordinator]):
    """An entity about the account."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: ListOrPickCoordinator, description: EntityDescription
    ) -> None:
        """Set up the entity."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.user_id}_{description.key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, coordinator.user_id)})


class PickEntity(CoordinatorEntity[ListOrPickCoordinator]):
    """An entity about one pick."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: ListOrPickCoordinator,
        pick: Pick,
        description: EntityDescription,
    ) -> None:
        """Set up the entity."""
        super().__init__(coordinator)
        self.entity_description = description
        self._last_pick = pick
        identifier = coordinator.pick_identifier(pick.id)
        self._attr_unique_id = f"{identifier}_{description.key}"
        assert coordinator.account_device_id
        self._attr_device_info = ChildDeviceInfo(
            identifiers={(DOMAIN, identifier)},
            parent_device_id=coordinator.account_device_id,
            name=pick.title,
        )

    @property
    def pick(self) -> Pick:
        """Return the pick, or how it last looked while it is missing."""
        self._last_pick = self.coordinator.picks.get(
            self._last_pick.id, self._last_pick
        )
        return self._last_pick

    @property
    @override
    def available(self) -> bool:
        return super().available and self._last_pick.id in self.coordinator.picks

    @property
    def voter_names(self) -> str:
        """Return how much of a voter's name to show."""
        names: str = self.coordinator.config_entry.options.get(
            CONF_VOTER_NAMES, NAMES_INITIAL
        )
        return names


def async_add_pick_entities(
    entry: ListOrPickConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
    create: Callable[[Pick], Iterable[Entity]],
) -> None:
    """Add entities for every pick, now and as new ones appear."""
    coordinator = entry.runtime_data
    added: dict[str, int] = {}

    @callback
    def add_new() -> None:
        new = [
            pick
            for pick in coordinator.picks.values()
            if added.get(pick.id) != coordinator.known_picks[pick.id]
        ]
        added.clear()
        added.update(coordinator.known_picks)
        if entities := [entity for pick in new for entity in create(pick)]:
            async_add_entities(entities)

    entry.async_on_unload(coordinator.async_add_listener(add_new))
    add_new()
