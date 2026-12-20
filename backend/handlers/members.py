"""Group membership handlers (P2-07)."""

from __future__ import annotations

from typing import Any

from handlers.groups import format_group
from services import database, invites, refs
from services.authorization import load_group_access, require_authenticated_sub
from services.constants import (
    DISPLAY_NAME_MAX,
    DISPLAY_NAME_MIN,
    GROUP_STATUS_OPEN,
    MAX_PARTICIPANTS,
    MEMBER_STATUS_ACTIVE,
)
from services.context import RequestContext
from services.errors import ApiError
from services.responses import ok
from services.validation import clean_text, reject_unknown_keys

_JOIN_GROUP_FIELDS = frozenset({"inviteCode", "displayName"})
_INVALID_INVITE_MESSAGE = "Invalid invite code"


def _map_join_cancellation(
    group_id: str,
    sub: str,
    exc: database.TransactionCanceled,
) -> ApiError:
    reasons = exc.reasons
    if len(reasons) > 0 and reasons[0] == "ConditionalCheckFailed":
        return ApiError(409, "ALREADY_MEMBER", "You are already a member of this group")
    if len(reasons) > 1 and reasons[1] == "ConditionalCheckFailed":
        return ApiError(409, "GROUP_NOT_OPEN", "Group is not open")

    if database.get_member(group_id, sub, consistent=True) is not None:
        return ApiError(409, "ALREADY_MEMBER", "You are already a member of this group")
    fresh_group = database.get_group(group_id, consistent=True)
    if fresh_group is None:
        return ApiError(404, "INVALID_INVITE", _INVALID_INVITE_MESSAGE)
    if fresh_group.get("status") != GROUP_STATUS_OPEN:
        return ApiError(409, "GROUP_NOT_OPEN", "Group is not open")
    raise exc


def join_group(ctx: RequestContext) -> dict[str, Any]:
    """POST /groups/{id}/join — join an OPEN group using a verified invite code."""
    sub = require_authenticated_sub(ctx)
    group_id = ctx.group_id

    reject_unknown_keys(ctx.body, _JOIN_GROUP_FIELDS)
    invite_code = clean_text(ctx.body.get("inviteCode"), 1, 64, "inviteCode")
    display_name = clean_text(
        ctx.body.get("displayName"), DISPLAY_NAME_MIN, DISPLAY_NAME_MAX, "displayName"
    )

    group = database.get_group(group_id, consistent=True)
    expected_hash = group.get("inviteCodeHash") if group is not None else None
    if not invites.verify_invite_code(group_id, invite_code, expected_hash) or group is None:
        raise ApiError(404, "INVALID_INVITE", _INVALID_INVITE_MESSAGE)

    if group.get("status") != GROUP_STATUS_OPEN:
        raise ApiError(409, "GROUP_NOT_OPEN", "Group is not open")

    if database.get_member(group_id, sub, consistent=True) is not None:
        raise ApiError(409, "ALREADY_MEMBER", "You are already a member of this group")

    members = database.list_members(group_id, consistent=True)
    active_count = sum(1 for m in members if m.get("memberStatus") == MEMBER_STATUS_ACTIVE)
    if active_count >= MAX_PARTICIPANTS:
        raise ApiError(409, "GROUP_FULL", "Group is full")

    now = database.now_iso()
    member_item: dict[str, Any] = {
        "groupId": group_id,
        "userSub": sub,
        "displayName": display_name,
        "wishlist": [],
        "exclusions": [],
        "memberStatus": MEMBER_STATUS_ACTIVE,
        "joinedAt": now,
        "winterWish": None,
        "kindnessCompleted": [],
        "GSI1PK": f"USER#{sub}",
        "GSI1SK": f"GROUP#{group_id}",
    }

    try:
        database.transact_write(
            [
                {
                    "op": "put",
                    "table": "members",
                    "item": member_item,
                    "condition": "attribute_not_exists(userSub)",
                },
                {
                    "op": "update",
                    "table": "groups",
                    "key": {"groupId": group_id},
                    "update": "SET inputVersion = inputVersion + :one",
                    "condition": "#status = :open",
                    "names": {"#status": "status"},
                    "values": {":one": 1, ":open": GROUP_STATUS_OPEN},
                },
            ]
        )
    except database.TransactionCanceled as exc:
        raise _map_join_cancellation(group_id, sub, exc) from exc

    return ok(
        {
            "group": format_group(
                group,
                is_organizer=(group.get("ownerSub") == sub),
                member_count=active_count + 1,
            )
        }
    )


def list_members(ctx: RequestContext) -> dict[str, Any]:
    """GET /groups/{id}/members — return ACTIVE members with privacy-safe fields only."""
    access = load_group_access(ctx)
    group_id = access.group["groupId"]
    owner_sub = access.group.get("ownerSub")
    caller_sub = access.member["userSub"]

    active_members = [
        m
        for m in database.list_members(group_id)
        if m.get("memberStatus") == MEMBER_STATUS_ACTIVE
    ]
    active_members.sort(
        key=lambda m: (m.get("joinedAt", ""), refs.member_ref(group_id, m["userSub"]))
    )

    members_payload = [
        {
            "memberRef": refs.member_ref(group_id, m["userSub"]),
            "displayName": m["displayName"],
            "isOrganizer": m["userSub"] == owner_sub,
            "isMe": m["userSub"] == caller_sub,
            "hasWishlist": bool(m.get("wishlist")),
            "hasExclusions": bool(m.get("exclusions")),
            **({"organizerContact": m["organizerContact"]} if m["userSub"] == owner_sub and isinstance(m.get("organizerContact"), str) else {}),
        }
        for m in active_members
    ]
    return ok({"members": members_payload})
