"""Events."""

from typing import override

from homeassistant.components.event import EventEntity, EventEntityDescription
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .activity import EVENT_TYPES, Activity
from .coordinator import ListOrPickConfigEntry
from .entity import AccountEntity

PARALLEL_UPDATES = 0

ACTIVITY = EventEntityDescription(
    key="activity", translation_key="activity", event_types=EVENT_TYPES
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ListOrPickConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the event entity."""
    async_add_entities([ActivityEvent(entry.runtime_data, ACTIVITY)])


class ActivityEvent(AccountEntity, EventEntity):
    """Everything that happens to the account's picks."""

    _unrecorded_attributes = frozenset({"options", "share_url"})

    @override
    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            self.coordinator.async_listen_activity(self._handle_activity)
        )

    @callback
    def _handle_activity(self, activity: Activity) -> None:
        pick = activity.pick
        self._trigger_event(
            activity.type,
            {
                "list_id": pick.id,
                "title": pick.title,
                "options": [option.name for option in pick.options],
                "picker_mode": pick.picker_mode.lower(),
                "my_role": pick.my_role,
                "closes_at": pick.due_date,
                "share_url": pick.share_url,
                **activity.data,
            },
        )
        self.async_write_ha_state()
