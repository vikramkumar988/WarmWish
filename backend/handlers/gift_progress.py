"""Private, self-reported gift progress and receipt confirmation."""

from __future__ import annotations

from typing import Any

from services import assignments_store, database
from services.authorization import load_group_access
from services.constants import GROUP_STATUS_REVEALING, MEMBER_STATUS_ACTIVE
from services.context import RequestContext
from services.errors import ApiError
from services.responses import ok
from services.validation import reject_unknown_keys

GIFT_STATUSES = frozenset({"PLANNING", "PURCHASED", "DELIVERED"})


def save_sender_progress(group: dict, member: dict, status: str, *, sync_only: bool = False) -> None:
    """Mirror a giver's progress onto the recipient's own record without revealing the giver."""
    group_id, giver = group["groupId"], member["userSub"]
    assignment = assignments_store.get_own(group_id, giver, consistent=True)
    if not assignment or assignment.get("drawVersion") != group.get("drawVersion"):
        raise ApiError(409, "INVALID_GROUP_STATE", "Your current match is unavailable")
    recipient = assignment.get("recipientSub")
    if not isinstance(recipient, str) or recipient == giver:
        raise ApiError(409, "INVALID_GROUP_STATE", "Your current match is unavailable")
    condition = "memberStatus = :active"
    values = {":status": status, ":active": MEMBER_STATUS_ACTIVE}
    if sync_only:
        condition += " AND giftProgress = :status"
    actions = [
        {"op": "update", "table": "members", "key": {"groupId": group_id, "userSub": giver},
         "update": "SET giftProgress = :status", "condition": condition, "values": values},
        {"op": "update", "table": "members", "key": {"groupId": group_id, "userSub": recipient},
         "update": "SET incomingGiftProgress = :status", "condition": "memberStatus = :active",
         "values": values},
    ]
    try:
        database.transact_write(actions)
    except database.TransactionCanceled:
        if not sync_only:
            raise ApiError(409, "INVALID_GROUP_STATE", "The match changed. Please refresh.") from None


def put_gift_progress(ctx: RequestContext) -> dict[str, Any]:
    """Update only the caller's own progress or receipt during the exchange."""
    access = load_group_access(ctx, allowed_statuses={GROUP_STATUS_REVEALING}, consistent=True)
    reject_unknown_keys(ctx.body, {"status", "received"})
    if set(ctx.body) == {"status"}:
        status = ctx.body["status"]
        if not isinstance(status, str) or status not in GIFT_STATUSES:
            raise ApiError(400, "VALIDATION_ERROR", "Invalid gift status")
        save_sender_progress(access.group, access.member, status)
        return ok({"giftProgress": status})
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
