"""Images."""

import io
from typing import override

import segno

from homeassistant.components.image import ImageEntity, ImageEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import ListOrPickConfigEntry, ListOrPickCoordinator
from .entity import PickEntity, async_add_pick_entities
from .pylistorpick import Pick
from .util import share_url

PARALLEL_UPDATES = 0

VOTE_QR = ImageEntityDescription(key="vote_qr", translation_key="vote_qr")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ListOrPickConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the images."""
    async_add_pick_entities(
        entry,
        async_add_entities,
        lambda pick: [VoteQrImage(hass, entry.runtime_data, pick)],
    )


def _qr_png(url: str) -> bytes:
    buffer = io.BytesIO()
    segno.make_qr(url, error="m").save(buffer, kind="png", scale=8, border=4)
    return buffer.getvalue()


class VoteQrImage(PickEntity, ImageEntity):
    """A QR code that opens the pick on a phone."""

    _attr_content_type = "image/png"

    def __init__(
        self, hass: HomeAssistant, coordinator: ListOrPickCoordinator, pick: Pick
    ) -> None:
        """Set up the image. The link never changes, so neither does the image."""
        PickEntity.__init__(self, coordinator, pick, VOTE_QR)
        ImageEntity.__init__(self, hass)
        self._attr_image_last_updated = pick.created_at or dt_util.utcnow()

    @override
    async def async_image(self) -> bytes | None:
        return await self.hass.async_add_executor_job(
            _qr_png, share_url(self.pick.share_url, "qr")
        )
