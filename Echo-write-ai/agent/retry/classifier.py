"""
Error classifier — separates retryable from fatal errors.
"""

from enum import Enum


class ErrorCategory(Enum):
    RETRYABLE = "retryable"
    FATAL = "fatal"
    UNKNOWN = "unknown"


# HTTP status codes that are always safe to retry
_RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504, 529})

# HTTP status codes that indicate a client problem — retry won't help
_FATAL_STATUS_CODES = frozenset({400, 401, 402, 403, 404})

# Exception types that indicate transient network issues
_RETRYABLE_EXCEPTIONS = frozenset({
    "ConnectionError",
    "TimeoutError",
    "RemoteDisconnected",
    "ConnectionResetError",
    "BrokenPipeError",
    # OpenAI SDK exceptions
    "APIConnectionError",
    "APITimeoutError",
})


def classify_error(status_code: int = None, exception: Exception = None) -> ErrorCategory:
    """Classify an error for retry decision-making.

    Rules (first match wins):
    1. HTTP 429 / 5xx / 529  → RETRYABLE
    2. HTTP 400-404             → FATAL
    3. Transient network errors → RETRYABLE
    4. Everything else          → UNKNOWN (retryable once as safety net)
    """
    if status_code is not None:
        if status_code in _RETRYABLE_STATUS_CODES:
            return ErrorCategory.RETRYABLE
        if status_code in _FATAL_STATUS_CODES:
            return ErrorCategory.FATAL

    if exception is not None:
        error_name = type(exception).__name__
        if error_name in _RETRYABLE_EXCEPTIONS:
            return ErrorCategory.RETRYABLE

    return ErrorCategory.UNKNOWN
