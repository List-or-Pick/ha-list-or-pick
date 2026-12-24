"""Small helpers shared by the platforms and actions."""

import hashlib

import segno

from homeassistant.const import __version__ as HA_VERSION
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er, instance_id
from homeassistant.loader import async_get_integration

from .const import DOMAIN, NAMES_FULL, NAMES_HIDDEN
from .pylistorpick import Pick

# What the server calls the way a pick was decided, in words an automation can use.
# Anything else passes through, so new ways to decide work without an update.
PICKED_BY = {
    "LISTER": "lister",
    "FIRST_VOTER": "first_voter",
    "RECIPIENT": "recipient",
}


async def async_version(hass: HomeAssistant) -> str:
    """Return the version of this integration."""
    return str((await async_get_integration(hass, DOMAIN)).version)


async def async_user_agent(hass: HomeAssistant) -> str:
    """Return the User-Agent. The server's firewall refuses requests without one."""
    return f"HomeAssistant/{HA_VERSION} list_or_pick/{await async_version(hass)}"


async def async_voter_key(hass: HomeAssistant, person: str) -> str:
    """Return a stable, anonymous key for a person in this home.

    The server allows one vote per key. Deriving it means that removing someone and
    adding them again doesn't give them a second vote.
    """
    entry = er.async_get(hass).async_get(person)
    seed = f"{await instance_id.async_get(hass)}:{entry.id if entry else person}"
    return hashlib.sha256(seed.encode()).hexdigest()[:32]


def picked_by(pick: Pick) -> str | None:
    """Return how a pick was decided."""
    if (raw := pick.winner_picked_by) is None:
        return None
    if raw == "AUTO":
        return "majority" if pick.selected_option_id else "no_votes"
    return PICKED_BY.get(raw, raw.lower())


def shown_name(name: str | None, privacy: str) -> str | None:
    """Return a voter's name as the privacy option allows."""
    if not name or privacy == NAMES_HIDDEN:
        return None
    return name if privacy == NAMES_FULL else f"{name[0].upper()}."


def qr_image(url: str) -> str:
    """Return a QR code that a web page can show."""
    return segno.make_qr(url, error="l").svg_data_uri(scale=4, border=2, light="#fff")


def share_url(url: str, medium: str) -> str:
    """Return a voting link, tagged with where it was shown."""
    separator = "&" if "?" in url else "?"
    return f"{url}{separator}utm_source=home_assistant&utm_medium={medium}"
