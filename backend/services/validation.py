"""Input validation and normalization helpers (D-51)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any
import unicodedata

from services.constants import BUDGET_MAX, BUDGET_MIN

try:
    from services.errors import ApiError  # type: ignore[import-not-found]
except ImportError:
    try:
        from app import ApiError
    except ImportError:
        from backend.app import ApiError  # type: ignore[import-not-found]


def clean_text(value: Any, min_len: int, max_len: int, field: str) -> str:
    """Normalize to NFC, strip control characters, trim whitespace, and validate length."""
    if not isinstance(value, str):
        raise ApiError(
            400,
            "VALIDATION_ERROR",
            f"Invalid {field}",
            details={field: "must be a string"},
        )

    normalized = unicodedata.normalize("NFC", value)
    stripped_controls = "".join(
        ch for ch in normalized if not unicodedata.category(ch).startswith("C")
    )
    cleaned = stripped_controls.strip()

    if len(cleaned) < min_len or len(cleaned) > max_len:
        reason = "too short" if len(cleaned) < min_len else "too long"
        raise ApiError(
            400,
            "VALIDATION_ERROR",
            f"Invalid {field}",
            details={field: reason},
        )
    return cleaned


def require_int(
    value: Any,
    *args: Any,
    field: str | None = None,
    min: int | None = None,
    max: int | None = None,
) -> int:
    """Validate that value is an integer (not bool) within [min_val, max_val]."""
    if len(args) == 3:
        min_val, max_val, positional_field = args
        field = field or positional_field
    elif len(args) == 1:
        field = field or args[0]
        min_val, max_val = min, max
    elif not args:
        min_val, max_val = min, max
    else:
        raise TypeError("require_int expects (value, min, max, field) or (value, field, min=, max=)")
    if field is None or min_val is None or max_val is None:
        raise TypeError("require_int requires a field, min, and max")
    if isinstance(value, bool) or not isinstance(value, int):
        raise ApiError(
            400,
            "VALIDATION_ERROR",
            f"Invalid {field}",
            details={field: "must be an integer"},
        )
    if value < min_val or value > max_val:
        reason = "too small" if value < min_val else "too large"
        raise ApiError(
            400,
            "VALIDATION_ERROR",
            f"Invalid {field}",
            details={field: reason},
        )
    return value


def require_list_of_text(
    value: Any,
    *args: Any,
    field: str | None = None,
    max_items: int | None = None,
    item_min: int = 1,
    item_max: int = 80,
) -> list[str]:
    """Validate a bounded list of plain-text strings."""
    if args and isinstance(args[0], str):
        field = field or args[0]
        if len(args) > 1:
            raise TypeError("Use keyword limits after the field name")
    elif len(args) == 4:
        max_items, item_min, item_max, positional_field = args
        field = field or positional_field
    elif args:
        raise TypeError("require_list_of_text expects (value, field, limits...) or legacy positional limits")
    if field is None or max_items is None:
        raise TypeError("require_list_of_text requires field and max_items")
    if not isinstance(value, list):
        raise ApiError(
            400,
            "VALIDATION_ERROR",
            f"Invalid {field}",
            details={field: "must be a list"},
        )
    if len(value) > max_items:
        raise ApiError(
            400,
            "VALIDATION_ERROR",
            f"Invalid {field}",
            details={field: f"at most {max_items} items allowed"},
        )
    return [
        clean_text(item, item_min, item_max, f"{field}[{idx}]")
        for idx, item in enumerate(value)
    ]


def reject_unknown_keys(body: Mapping[str, Any], allowed: Iterable[str]) -> None:
    """Reject any keys not in the allowed set with VALIDATION_ERROR."""
    if not isinstance(body, Mapping):
        raise ApiError(400, "VALIDATION_ERROR", "Request body must be a JSON object")
    allowed_set = set(allowed)
    unknown = sorted(str(key) for key in body.keys() if key not in allowed_set)
    if unknown:
        raise ApiError(
            400,
            "VALIDATION_ERROR",
            "Unknown fields in request body",
            details={key: "unknown" for key in unknown},
        )


def require_budget_range(budget_min: Any, budget_max: Any) -> tuple[int, int]:
    """Validate integer INR budget bounds (0 <= min <= max <= 100000)."""
    parsed_min = require_int(budget_min, BUDGET_MIN, BUDGET_MAX, "budgetMin")
    parsed_max = require_int(budget_max, BUDGET_MIN, BUDGET_MAX, "budgetMax")
    if parsed_min > parsed_max:
        raise ApiError(
            400,
            "VALIDATION_ERROR",
            "Invalid budget range",
            details={"budgetMin": "must be less than or equal to budgetMax"},
        )
    return parsed_min, parsed_max
