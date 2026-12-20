"""Private, self-reported gift progress and receipt confirmation."""

from __future__ import annotations

from typing import Any

from services import database
from services.authorization import load_group_access
from services.constants import GROUP_STATUS_REVEALING, MEMBER_STATUS_ACTIVE
from services.context import RequestContext
from services.errors import ApiError
from services.responses import ok
from services.validation import reject_unknown_keys

GIFT_STATUSES = frozenset({"PLANNING", "PURCHASED", "DELIVERED"})


def put_gift_progress(ctx: RequestContext) -> dict[str, Any]:
    """Update only the caller's own progress or receipt during the exchange."""
    access = load_group_access(ctx, allowed_statuses={GROUP_STATUS_REVEALING}, consistent=True)
    reject_unknown_keys(ctx.body, {"status", "received"})
    if set(ctx.body) == {"status"}:
        status = ctx.body["status"]
        if not isinstance(status, str) or status not in GIFT_STATUSES:
            raise ApiError(400, "VALIDATION_ERROR", "Invalid gift status")
        attribute, value = "giftProgress", status
    elif set(ctx.body) == {"received"} and isinstance(ctx.body["received"], bool):
        attribute, value = "giftReceived", ctx.body["received"]
    else:
        raise ApiError(400, "VALIDATION_ERROR", "Provide either status or received")
    try:
        database.update_item(
            "members", {"groupId": access.group["groupId"], "userSub": access.member["userSub"]},
            "SET #attribute = :value", condition="memberStatus = :active",
            names={"#attribute": attribute}, values={":value": value, ":active": MEMBER_STATUS_ACTIVE},
        )
    except database.ConditionalCheckFailed as exc:
        raise ApiError(404, "NOT_FOUND", "Group not found") from exc
    return ok({attribute: value})
