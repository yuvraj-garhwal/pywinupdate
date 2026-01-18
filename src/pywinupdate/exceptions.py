"""Custom exceptions for pywinupdate."""


class PyWinUpdateError(Exception):
    """Base exception for pywinupdate."""

    pass


class UpdateNotFoundError(PyWinUpdateError):
    """Raised when an update cannot be found."""

    def __init__(self, update_id: str) -> None:
        self.update_id = update_id
        super().__init__(f"Update not found: {update_id}")


class FetchError(PyWinUpdateError):
    """Raised when there's an error fetching update data."""

    def __init__(self, message: str, cause: Exception | None = None) -> None:
        self.cause = cause
        super().__init__(message)


class InvalidUpdateIdError(PyWinUpdateError):
    """Raised when an invalid update ID is provided."""

    def __init__(self, update_id: str, reason: str = "") -> None:
        self.update_id = update_id
        message = f"Invalid update ID: {update_id}"
        if reason:
            message += f" - {reason}"
        super().__init__(message)


class AuthorizationError(PyWinUpdateError):
    """Raised when authorization fails."""

    def __init__(self, message: str = "Authorization failed") -> None:
        super().__init__(message)


class CookieExpiredError(PyWinUpdateError):
    """Raised when the session cookie has expired."""

    def __init__(self) -> None:
        super().__init__("Session cookie has expired, re-authorization required")
