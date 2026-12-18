"""API error type shared by every handler."""


class ApiError(Exception):
    """Expected request failure with a stable HTTP status and error code."""

    def __init__(self, status: int, code: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details
