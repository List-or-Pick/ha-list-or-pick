"""Serves the Tonight card, so that it needs no separate install."""

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig  # type: ignore[attr-defined]
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .util import async_version

URL = f"/{DOMAIN}/card"
FILES = ("tonight.js", "outfit.woff2", "dm-sans.woff2")


async def async_setup_card(hass: HomeAssistant) -> None:
    """Load the card on every dashboard."""
    if "frontend" not in hass.config.components:
        return
    folder = Path(__file__).parent / "card"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(f"{URL}/{name}", str(folder / name)) for name in FILES]
    )
    # The version makes browsers fetch the card again after an update
    add_extra_js_url(hass, f"{URL}/tonight.js?v={await async_version(hass)}")
