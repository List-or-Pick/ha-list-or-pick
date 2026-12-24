"""List or Pick: vote on dinner, movies or anything else, together."""

from awesomeversion import AwesomeVersion

from homeassistant.const import CONF_TOKEN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .const import CONF_SERVER, DOMAIN, LOGGER, SERVERS
from .coordinator import ListOrPickConfigEntry, ListOrPickCoordinator
from .pylistorpick import ListOrPickClient, ListOrPickError
from .services import async_setup_services
from .tonight_card import async_setup_card
from .util import async_user_agent, async_version

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.EVENT,
    Platform.IMAGE,
    Platform.SELECT,
    Platform.SENSOR,
]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the actions."""
    async_setup_services(hass)
    await async_setup_card(hass)
    return True


async def _async_client(
    hass: HomeAssistant, entry: ListOrPickConfigEntry
) -> ListOrPickClient:
    return ListOrPickClient(
        async_get_clientsession(hass),
        SERVERS[entry.data[CONF_SERVER]],
        entry.data[CONF_TOKEN],
        user_agent=await async_user_agent(hass),
    )


async def async_setup_entry(hass: HomeAssistant, entry: ListOrPickConfigEntry) -> bool:
    """Set up an account."""
    client = await _async_client(hass, entry)
    coordinator = ListOrPickCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    coordinator.async_register_account_device()
    entry.runtime_data = coordinator
    await _async_check_version(hass, client)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_check_version(hass: HomeAssistant, client: ListOrPickClient) -> None:
    """Ask for an update when the server no longer supports this version."""
    try:
        oldest = await client.min_supported_version()
    except ListOrPickError as err:
        LOGGER.debug("Could not check the supported version: %s", err)
        return
    version = await async_version(hass)
    if oldest and AwesomeVersion(version) < AwesomeVersion(oldest):
        ir.async_create_issue(
            hass,
            DOMAIN,
            "unsupported_version",
            is_fixable=False,
            severity=ir.IssueSeverity.ERROR,
            translation_key="unsupported_version",
            translation_placeholders={"version": version, "oldest": oldest},
        )
    else:
        ir.async_delete_issue(hass, DOMAIN, "unsupported_version")


async def async_unload_entry(hass: HomeAssistant, entry: ListOrPickConfigEntry) -> bool:
    """Unload an account."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: ListOrPickConfigEntry) -> None:
    """Disconnect from the account, so the token stops working."""
    try:
        await (await _async_client(hass, entry)).disconnect()
    except ListOrPickError as err:
        LOGGER.debug("Could not revoke the token: %s", err)
