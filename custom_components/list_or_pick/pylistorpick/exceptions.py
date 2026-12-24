"""Errors raised by the client."""

from datetime import datetime


class ListOrPickError(Exception):
    """Base class for every error raised here."""


class ListOrPickConnectionError(ListOrPickError):
    """The server could not be reached or answered with a server error."""


class ListOrPickAuthError(ListOrPickError):
    """The token is no longer valid."""


class ListOrPickRateLimitError(ListOrPickError):
    """Too many requests."""

    def __init__(self, message: str, retry_after: float | None) -> None:
        """Keep how long the server asked us to wait, in seconds."""
        super().__init__(message)
        self.retry_after = retry_after


class ListOrPickRejectedError(ListOrPickError):
    """The server understood the request and refused it."""

    def __init__(self, message: str, status: int, reason: str | None = None) -> None:
        """Keep the HTTP status and the machine-readable reason."""
        super().__init__(message)
        self.status = status
        self.reason = reason


class ListOrPickQuotaError(ListOrPickRejectedError):
    """The account used up its lists for this month."""

    def __init__(
        self, message: str, monthly_limit: int | None, resets_at: datetime | None
    ) -> None:
        """Keep the limit and when it resets."""
        super().__init__(message, 403, "MONTHLY_LIMIT_REACHED")
        self.monthly_limit = monthly_limit
        self.resets_at = resets_at


class ListOrPickLinkDeniedError(ListOrPickError):
    """The person refused to connect."""


class ListOrPickLinkExpiredError(ListOrPickError):
    """The code was not approved in time."""
