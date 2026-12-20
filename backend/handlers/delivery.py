"""Opt-in gift handover instructions for the caller's group membership."""

from __future__ import annotations

from typing import Any

from services import database
from services.authorization import load_group_access
from services.constants import MEMBER_STATUS_ACTIVE
from services.context import RequestContext
from services.errors import ApiError
from services.responses import ok
from services.validation import clean_text, reject_unknown_keys

DELIVERY_METHODS = frozenset({"HOST", "MEET", "COURIER"})


def public_preferences(value: Any) -> dict[str, str] | None:
    """Return only validated, explicitly saved instructions for a matched giver."""
    if not isinstance(value, dict) or not isinstance(value.get("method"), str) or value["method"] not in DELIVERY_METHODS:
        return None
    instructions = value.get("instructions", "")
    if not isinstance(instructions, str) or len(instructions) > 240:
        return None
    result = {"method": value["method"], "instructions": instructions}
    address = value.get("address")
    if value["method"] in {"MEET", "COURIER"} and isinstance(address, str) and 0 < len(address) <= 240:
        result["address"] = address
    return result


def put_delivery(ctx: RequestContext) -> dict[str, Any]:
    """Save or clear the caller's preferences, shared only through their match's reveal."""
    if "organizerContact" in ctx.body:
        access = load_group_access(ctx, organizer_only=True)
        reject_unknown_keys(ctx.body, {"organizerContact"})
        raw = ctx.body["organizerContact"]
        contact = None if raw is None else clean_text(raw, 1, 160, "organizerContact")
        try:
            database.update_item(
                "members", {"groupId": access.group["groupId"], "userSub": access.member["userSub"]},
                "SET organizerContact = :contact", condition="memberStatus = :active",
                values={":contact": contact, ":active": MEMBER_STATUS_ACTIVE},
            )
        except database.ConditionalCheckFailed as exc:
            raise ApiError(404, "NOT_FOUND", "Group not found") from exc
        return ok({"organizerContact": contact})
    # Members can revoke sharing even after the exchange is complete.
    access = load_group_access(ctx)
    reject_unknown_keys(ctx.body, {"preferences"})
    if "preferences" not in ctx.body:
        raise ApiError(400, "VALIDATION_ERROR", "Missing preferences")
    value = ctx.body["preferences"]
    preferences = None
    if value is not None:
        if not isinstance(value, dict):
            raise ApiError(400, "VALIDATION_ERROR", "Invalid preferences")
        reject_unknown_keys(value, {"method", "instructions", "address"})
        method = value.get("method")
        if not isinstance(method, str) or method not in DELIVERY_METHODS:
            raise ApiError(400, "VALIDATION_ERROR", "Invalid delivery method")
        instructions = clean_text(value.get("instructions", ""), 0, 240, "instructions")
        preferences = {"method": method, "instructions": instructions}
        if "address" in value:
            address = clean_text(value["address"], 0, 240, "address")
            if address and method not in {"MEET", "COURIER"}:
                raise ApiError(400, "VALIDATION_ERROR", "Address is only available for meeting or courier delivery")
            if address:
                preferences["address"] = address
    try:
        database.update_item(
            "members", {"groupId": access.group["groupId"], "userSub": access.member["userSub"]},
            "SET deliveryPreferences = :preferences", condition="memberStatus = :active",
            values={":preferences": preferences, ":active": MEMBER_STATUS_ACTIVE},
        )
    except database.ConditionalCheckFailed as exc:
        raise ApiError(404, "NOT_FOUND", "Group not found") from exc
    return ok({"deliveryPreferences": preferences})
