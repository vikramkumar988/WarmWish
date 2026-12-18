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
        raise ApiError(
            400,
            "VALIDATION_ERROR",
            f"Invalid {field}",
            details={field: f"length must be between {min_len} and {max_len}"},
        )
    return cleaned


def require_int(value: Any, min_val: int, max_val: int, field: str) -> int:
    """Validate that value is an integer (not bool) within [min_val, max_val]."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ApiError(
            400,
            "VALIDATION_ERROR",
            f"Invalid {field}",
            details={field: "must be an integer"},
        )
    if value < min_val or value > max_val:
        raise ApiError(
            400,
            "VALIDATION_ERROR",
            f"Invalid {field}",
            details={field: f"must be between {min_val} and {max_val}"},
        )
    return value


def require_list_of_text(
    value: Any,
    max_items: int,
    item_min: int,
    item_max: int,
    field: str,
) -> list[str]:
    """Validate a bounded list of plain-text strings."""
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
            details={key: "unknown field" for key in unknown},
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
