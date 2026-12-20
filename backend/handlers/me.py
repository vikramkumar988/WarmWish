"""Caller's own group profile handler (P2-06)."""

from __future__ import annotations

from typing import Any

from handlers.delivery import public_preferences
from services import refs
from services.authorization import load_group_access
from services.context import RequestContext
from services.responses import ok


def _format_winter_wish(raw_wish: Any) -> dict[str, Any] | None:
    if not isinstance(raw_wish, dict):
        return None
    return {
        "text": raw_wish["text"],
        "status": raw_wish["status"],
        "createdAt": raw_wish["createdAt"],
    }


def get_me(ctx: RequestContext) -> dict[str, Any]:
    """GET /groups/{id}/me — return the caller's own wishlist, exclusions (as refs), and wish."""
    access = load_group_access(ctx, consistent=True)
    group_id = access.group["groupId"]
    member = access.member

    raw_exclusions = member.get("exclusions") or []
    exclusion_refs = [refs.member_ref(group_id, excl_sub) for excl_sub in raw_exclusions]

    return ok(
        {
            "memberRef": refs.member_ref(group_id, access.member["userSub"]),
            "displayName": member["displayName"],
            "isOrganizer": access.is_organizer,
            "wishlist": list(member.get("wishlist") or []),
            "exclusions": exclusion_refs,
            "winterWish": _format_winter_wish(member.get("winterWish")),
            **({"deliveryPreferences": public_preferences(member.get("deliveryPreferences"))} if "deliveryPreferences" in member else {}),
            **({"organizerContact": member.get("organizerContact")} if access.is_organizer and "organizerContact" in member else {}),
            **({"giftProgress": member["giftProgress"]} if "giftProgress" in member else {}),
            **({"giftReceived": member["giftReceived"]} if "giftReceived" in member else {}),
            **({"incomingGiftProgress": member["incomingGiftProgress"]} if "incomingGiftProgress" in member else {}),
            "matchRevealed": bool(
                member.get("matchRevealedVersion") == access.group.get("drawVersion")
                and member.get("matchRevealedVersion") is not None
            ) or bool(member.get("giftProgress")),
        }
    )
