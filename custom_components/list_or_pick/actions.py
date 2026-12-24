"""Run a change on the server and explain what went wrong."""

from collections.abc import Awaitable

from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import ListOrPickCoordinator
from .pylistorpick import (
    ListOrPickAuthError,
    ListOrPickError,
    ListOrPickQuotaError,
    ListOrPickRateLimitError,
    ListOrPickRejectedError,
)


async def async_run[T](
    coordinator: ListOrPickCoordinator, call: Awaitable[T], *, refresh: bool = True
) -> T:
    """Wait for a change, then show its result right away."""
    entry = coordinator.config_entry
    try:
        result = await call
    except ListOrPickAuthError as err:
        entry.async_start_reauth(coordinator.hass)
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="auth_failed"
        ) from err
    except ListOrPickQuotaError as err:
        account = coordinator.data.account
        resets_at = err.resets_at or account.resets_at
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="quota_reached",
            translation_placeholders={
                "limit": str(err.monthly_limit or account.monthly_limit or ""),
                "account": account.display_name or entry.title,
                "date": f"{dt_util.as_local(resets_at):%B %-d}" if resets_at else "-",
            },
        ) from err
    except ListOrPickRateLimitError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="refused",
            translation_placeholders={"message": str(err)},
        ) from err
    except ListOrPickRejectedError as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="refused",
            translation_placeholders={"message": str(err)},
        ) from err
    except ListOrPickError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="cannot_connect",
            translation_placeholders={"error": str(err)},
        ) from err
    if refresh:
        await coordinator.async_refresh()
    return result
