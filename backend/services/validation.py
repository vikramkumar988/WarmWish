"""Request-body checks. Failure details never echo the rejected value."""

import re
import unicodedata

from services.errors import ApiError

_FIELD_NAME = re.compile(r"[A-Za-z][A-Za-z0-9]{0,40}")


def clean_text(value, min, max, field):
    """NFC-normalise, strip control characters, trim, and enforce length bounds."""
    if not isinstance(value, str):
        _fail(field, "must be text")
    text = unicodedata.normalize("NFC", value)
    text = "".join(char for char in text if unicodedata.category(char) != "Cc")
    text = text.strip()
    if len(text) < min:
        _fail(field, "too short")
    if len(text) > max:
        _fail(field, "too long")
    return text


def require_int(value, field, min=None, max=None):
    """Accept a whole number. Booleans and strings are rejected."""
    if isinstance(value, bool) or not isinstance(value, int):
        _fail(field, "must be an integer")
    if min is not None and value < min:
        _fail(field, "too small")
    if max is not None and value > max:
        _fail(field, "too large")
    return value


def require_list_of_text(value, field, *, max_items, item_min, item_max):
    """Return a list of cleaned strings, bounded by `max_items`."""
    if not isinstance(value, list):
        _fail(field, "must be a list")
    if len(value) > max_items:
        _fail(field, "too long")
    return [clean_text(item, item_min, item_max, field) for item in value]


def reject_unknown_keys(body, allowed):
    """Raise VALIDATION_ERROR when `body` contains keys outside `allowed`."""
    if not isinstance(body, dict):
        _fail("body", "must be an object")
    allowed_keys = set(allowed)
    unknown = [key for key in body if key not in allowed_keys]
    if not unknown:
        return
    details = {}
    for key in unknown:
        label = key if isinstance(key, str) and _FIELD_NAME.fullmatch(key) else "field"
        details[label] = "unknown"
    raise ApiError(400, "VALIDATION_ERROR", "The request is invalid", details=details)


def _fail(field, reason):
    label = field if isinstance(field, str) and _FIELD_NAME.fullmatch(field) else "value"
    raise ApiError(400, "VALIDATION_ERROR", "The request is invalid", details={label: reason})
