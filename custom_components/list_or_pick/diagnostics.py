"""Diagnostics."""

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_TOKEN
from homeassistant.core import HomeAssistant
from homeassistant.helpers.json import json_dumps
from homeassistant.util.json import json_loads

from .const import CONF_DISPLAY_NAME, CONF_NOTIFY_ACTION, CONF_PERSON, CONF_VOTER_KEY
from .coordinator import ListOrPickConfigEntry

TO_REDACT = {
    CONF_TOKEN,
    CONF_DISPLAY_NAME,
    CONF_NOTIFY_ACTION,
    CONF_PERSON,
    CONF_VOTER_KEY,
    "user_id",
    "voter_name",
    "creator_name",
    "name",
    "title",
    "share_url",
    "image_url",
    # A pick's id is all it takes to open the pick
    "id",
    # An option's id can name the place or movie
    "selected_option_id",
    "my_vote",
    "option_id",
    "counts",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ListOrPickConfigEntry
) -> dict[str, Any]:
    """Return what helps to find a problem, without names or secrets."""
    coordinator = entry.runtime_data
    return {
        "data": async_redact_data(dict(entry.data), TO_REDACT),
        "options": dict(entry.options),
        "voters": [
            async_redact_data(dict(subentry.data), TO_REDACT)
            for subentry in entry.subentries.values()
        ],
        "last_update_success": coordinator.last_update_success,
        "snapshot": async_redact_data(
            # Redacting skips tuples, so turn everything into lists first
            json_loads(json_dumps(asdict(coordinator.data))),
            TO_REDACT,
        ),
    }
