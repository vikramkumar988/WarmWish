"""Freeze-before-disclose reveal handler (P4-06, D-13, D-26, D-53)."""

from __future__ import annotations

from typing import Any

from handlers.delivery import public_preferences
from handlers.gift_progress import GIFT_STATUSES, save_sender_progress
from services import assignments_store, database
from services.authorization import load_group_access
from services.constants import (
    GROUP_STATUS_COMPLETED,
    GROUP_STATUS_DRAWN,
    GROUP_STATUS_OPEN,
    GROUP_STATUS_REVEALING,
    MEMBER_STATUS_ACTIVE,
)
from services.context import RequestContext
from services.errors import ApiError
from services.responses import ok


_REVEALABLE_STATUSES = frozenset(
    {GROUP_STATUS_DRAWN, GROUP_STATUS_REVEALING, GROUP_STATUS_COMPLETED}
)


def _draw_conflict() -> ApiError:
    return ApiError(409, "DRAW_CONFLICT", "Group state changed during reveal; please retry")


def _read_assignment(group_id: str, giver_sub: str) -> dict[str, Any]:
    assignment = assignments_store.get_own(group_id, giver_sub, consistent=True)
    if assignment is None:
        raise ApiError(404, "NOT_FOUND", "Your draw could not be found")
    if not isinstance(assignment.get("recipientSub"), str) or not assignment["recipientSub"]:
        raise ApiError(500, "INTERNAL_ERROR", "Reveal data is unavailable")
    try:
        assignment["drawVersion"] = int(assignment["drawVersion"])
    except (KeyError, TypeError, ValueError):
        raise ApiError(500, "INTERNAL_ERROR", "Reveal data is unavailable") from None
    return assignment


def handle_reveal(ctx: RequestContext) -> dict[str, Any]:
    """GET /groups/{id}/reveal — freeze the draw before disclosing only this caller's match."""
    # A conditional failure can mean a redraw won the race. Re-read membership,
    # group state, and this caller's row once, then retry against that version.
    for attempt in range(2):
        access = load_group_access(ctx, consistent=True)
        group = access.group
        group_id = group["groupId"]
        status = group.get("status")

        if status == GROUP_STATUS_OPEN:
            raise ApiError(409, "NOT_DRAWN", "The organizer has not drawn names yet")
        if status not in _REVEALABLE_STATUSES:
            raise ApiError(409, "INVALID_GROUP_STATE", "Reveal is not available in this group state")

        assignment = _read_assignment(group_id, access.member["userSub"])
        try:
            group_draw_version = int(group["drawVersion"])
        except (KeyError, TypeError, ValueError):
            raise ApiError(500, "INTERNAL_ERROR", "Reveal data is unavailable") from None

        if assignment["drawVersion"] != group_draw_version:
            if attempt == 0:
                continue
            raise _draw_conflict()

        if status == GROUP_STATUS_DRAWN:
            try:
                # The status condition makes this the single first-reveal write.
                # Set directly because Groups stores revealStartedAt as DynamoDB NULL;
                # if_not_exists would treat that existing NULL attribute as present.
                database.update_item(
                    "groups",
                    {"groupId": group_id},
                    "SET #status = :revealing, revealStartedAt = :now",
                    condition="#status = :drawn AND drawVersion = :assignment_version",
                    names={"#status": "status"},
                    values={
                        ":revealing": GROUP_STATUS_REVEALING,
                        ":drawn": GROUP_STATUS_DRAWN,
                        ":assignment_version": assignment["drawVersion"],
                        ":now": database.now_iso(),
                    },
                )
            except database.ConditionalCheckFailed:
                if attempt == 0:
                    continue
                raise _draw_conflict() from None

        break
    else:  # pragma: no cover — the loop either returns or raises on its second pass.
        raise _draw_conflict()

    recipient = database.get_member(
        group_id,
        assignment["recipientSub"],
        consistent=True,
    )
    if recipient is None:
        raise ApiError(500, "INTERNAL_ERROR", "Reveal data is unavailable")

    recipient_withdrawn = recipient.get("memberStatus") != MEMBER_STATUS_ACTIVE
    if recipient_withdrawn:
        wishlist: list[str] = []
        winter_wish_text = None
    else:
        stored_wishlist = recipient.get("wishlist")
        wishlist = [item for item in stored_wishlist if isinstance(item, str)] if isinstance(stored_wishlist, list) else []
        winter_wish = recipient.get("winterWish")
        winter_wish_text = winter_wish.get("text") if isinstance(winter_wish, dict) else None
        if not isinstance(winter_wish_text, str):
            winter_wish_text = None

    display_name = recipient.get("displayName")
    if not isinstance(display_name, str):
        raise ApiError(500, "INTERNAL_ERROR", "Reveal data is unavailable")

    preferences = None if recipient_withdrawn else public_preferences(recipient.get("deliveryPreferences"))
    if access.member.get("matchRevealedVersion") != assignment["drawVersion"]:
        try:
            database.update_item(
                "members", {"groupId": group_id, "userSub": access.member["userSub"]},
                "SET matchRevealedVersion = :version", condition="memberStatus = :active",
                values={":version": assignment["drawVersion"], ":active": MEMBER_STATUS_ACTIVE},
            )
        except database.ConditionalCheckFailed:
            raise ApiError(404, "NOT_FOUND", "Group not found") from None
    previous_progress = access.member.get("giftProgress")
    if not recipient_withdrawn and previous_progress in GIFT_STATUSES and not recipient.get("incomingGiftProgress"):
        save_sender_progress(group, access.member, previous_progress, sync_only=True)
    return ok(
        {
            "drawVersion": assignment["drawVersion"],
            "recipientWithdrawn": recipient_withdrawn,
            "recipient": {
                "displayName": display_name,
                "wishlist": wishlist,
                "winterWishText": winter_wish_text,
                **({"deliveryPreferences": preferences} if preferences is not None else {}),
                **({"giftReceived": True} if not recipient_withdrawn and recipient.get("giftReceived") is True else {}),
            },
            "budgetMin": int(group["budgetMin"]),
            "budgetMax": int(group["budgetMax"]),
            **({"exchangeDate": group["exchangeDate"]} if group.get("exchangeDate") else {}),
        }
    )
