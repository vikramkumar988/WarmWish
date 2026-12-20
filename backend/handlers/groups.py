"""Group creation, listing, and detail handlers (P2-06)."""

from __future__ import annotations

from datetime import date
from typing import Any

from services import database, invites
from services.authorization import load_group_access, require_authenticated_sub
from services.constants import (
    DISPLAY_NAME_MAX,
    DISPLAY_NAME_MIN,
    GROUP_NAME_MAX,
    GROUP_NAME_MIN,
    GROUP_STATUS_OPEN,
    MEMBER_STATUS_ACTIVE,
)
from services.context import RequestContext
from services.errors import ApiError
from services.responses import ok
from services.validation import clean_text, reject_unknown_keys, require_budget_range

_CREATE_GROUP_FIELDS = frozenset({"groupName", "budgetMin", "budgetMax", "displayName", "exchangeDate"})
_UPDATE_SETTINGS_FIELDS = frozenset({"groupName", "budgetMin", "budgetMax", "exchangeDate"})
_OPEN_ONLY = frozenset({GROUP_STATUS_OPEN})


def _exchange_date(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        try:
            parsed = date.fromisoformat(value)
            if parsed.isoformat() == value:
                return value
        except ValueError:
            pass
    raise ApiError(400, "VALIDATION_ERROR", "Exchange date must be a valid YYYY-MM-DD date")


def format_group(
    group: dict[str, Any],
    *,
    is_organizer: bool,
    member_count: int,
) -> dict[str, Any]:
    """Build the public Group response shape from INTERFACES.md §4."""
    payload: dict[str, Any] = {
        "groupId": group["groupId"],
        "groupName": group["groupName"],
        "budgetMin": int(group["budgetMin"]),
        "budgetMax": int(group["budgetMax"]),
        "status": group["status"],
        "drawVersion": int(group.get("drawVersion", 0)),
        "revealStartedAt": group.get("revealStartedAt"),
        "createdAt": group["createdAt"],
        "isOrganizer": is_organizer,
        "memberCount": member_count,
    }
    if group.get("exchangeDate"):
        payload["exchangeDate"] = group["exchangeDate"]
    if is_organizer:
        rescue_tasks = group.get("rescueTasks") or []
        payload["openRescueTasks"] = sum(
            1 for task in rescue_tasks if isinstance(task, dict) and task.get("status") == "OPEN"
        )
    return payload


def create_group(ctx: RequestContext) -> dict[str, Any]:
    """POST /groups — create a group and the organizer's ACTIVE membership atomically."""
    sub = require_authenticated_sub(ctx)
    reject_unknown_keys(ctx.body, _CREATE_GROUP_FIELDS)

    group_name = clean_text(
        ctx.body.get("groupName"), GROUP_NAME_MIN, GROUP_NAME_MAX, "groupName"
    )
    budget_min, budget_max = require_budget_range(
        ctx.body.get("budgetMin"), ctx.body.get("budgetMax")
    )
    display_name = clean_text(
        ctx.body.get("displayName"), DISPLAY_NAME_MIN, DISPLAY_NAME_MAX, "displayName"
    )
    exchange_date = _exchange_date(ctx.body.get("exchangeDate"))

    group_id = database.new_id()
    invite_token, invite_code_hash = invites.create_invite_credentials(group_id)
    now = database.now_iso()

    group_item: dict[str, Any] = {
        "groupId": group_id,
        "ownerSub": sub,
        "groupName": group_name,
        "inviteCodeHash": invite_code_hash,
        "budgetMin": budget_min,
        "budgetMax": budget_max,
        "status": GROUP_STATUS_OPEN,
        "drawVersion": 0,
        "inputVersion": 0,
        "revealStartedAt": None,
        "createdAt": now,
        "integrityReport": None,
        "rescueTasks": [],
    }
    if exchange_date is not None:
        group_item["exchangeDate"] = exchange_date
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

    database.transact_write(
        [
            {
                "op": "put",
                "table": "groups",
                "item": group_item,
                "condition": "attribute_not_exists(groupId)",
            },
            {
                "op": "put",
                "table": "members",
                "item": member_item,
                "condition": "attribute_not_exists(userSub)",
            },
        ]
    )

    return ok(
        {
            "group": format_group(group_item, is_organizer=True, member_count=1),
            "inviteToken": invite_token,
        },
        status=201,
    )


def list_groups(ctx: RequestContext) -> dict[str, Any]:
    """GET /groups — list the caller's ACTIVE groups via GSI1 + BatchGetItem."""
    sub = require_authenticated_sub(ctx)
    memberships = database.query_user_memberships(sub)
    active_group_ids = [
        row["groupId"]
        for row in memberships
        if row.get("memberStatus") == MEMBER_STATUS_ACTIVE and row.get("groupId")
    ]
    groups_by_id = database.batch_get_groups(active_group_ids)

    ordered = sorted(
        (groups_by_id[gid] for gid in active_group_ids if gid in groups_by_id and groups_by_id[gid].get("status") != "DELETING"),
        key=lambda g: (g.get("createdAt", ""), g["groupId"]),
        reverse=True,
    )
    summaries = [
        {
            "groupId": group["groupId"],
            "groupName": group["groupName"],
            "status": group["status"],
            "isOrganizer": group.get("ownerSub") == sub,
        }
        for group in ordered
    ]
    return ok({"groups": summaries})


def get_group(ctx: RequestContext) -> dict[str, Any]:
    """GET /groups/{id} — return group details for an ACTIVE member (any status)."""
    access = load_group_access(ctx)
    members = database.list_members(access.group["groupId"])
    active_count = sum(1 for m in members if m.get("memberStatus") == MEMBER_STATUS_ACTIVE)
    return ok(
        format_group(
            access.group,
            is_organizer=access.is_organizer,
            member_count=active_count,
        )
    )


def update_settings(ctx: RequestContext) -> dict[str, Any]:
    """PUT /groups/{id}/settings — update group name/budget (organizer, OPEN only)."""
    access = load_group_access(ctx, organizer_only=True, allowed_statuses=_OPEN_ONLY)
    reject_unknown_keys(ctx.body, _UPDATE_SETTINGS_FIELDS)
    if not ctx.body:
        raise ApiError(
            400,
            "VALIDATION_ERROR",
            "At least one setting must be provided",
            details={"body": "must not be empty"},
        )

    group = access.group
    group_id = group["groupId"]

    group_name = (
        clean_text(ctx.body["groupName"], GROUP_NAME_MIN, GROUP_NAME_MAX, "groupName")
        if "groupName" in ctx.body
        else group["groupName"]
    )
    raw_min = ctx.body["budgetMin"] if "budgetMin" in ctx.body else int(group["budgetMin"])
    raw_max = ctx.body["budgetMax"] if "budgetMax" in ctx.body else int(group["budgetMax"])
    budget_min, budget_max = require_budget_range(raw_min, raw_max)
    date_update = _exchange_date(ctx.body["exchangeDate"]) if "exchangeDate" in ctx.body else None
    update = "SET groupName = :groupName, budgetMin = :budgetMin, budgetMax = :budgetMax"
    values = {":groupName": group_name, ":budgetMin": budget_min,
              ":budgetMax": budget_max, ":open": GROUP_STATUS_OPEN}
    if "exchangeDate" in ctx.body:
        update += ", exchangeDate = :date"
        values[":date"] = date_update

    try:
        updated_group = database.update_item(
            "groups",
            {"groupId": group_id},
            update,
            condition="#status = :open",
            names={"#status": "status"},
            values=values,
        )
    except database.ConditionalCheckFailed as exc:
        raise ApiError(409, "GROUP_NOT_OPEN", "Group is not open") from exc

    members = database.list_members(group_id)
    active_count = sum(1 for m in members if m.get("memberStatus") == MEMBER_STATUS_ACTIVE)
    return ok(
        {
            "group": format_group(
                updated_group,
                is_organizer=True,
                member_count=active_count,
            )
        }
    )


def rotate_invite(ctx: RequestContext) -> dict[str, Any]:
    """POST /groups/{id}/invite — rotate the invite token immediately (organizer, OPEN only)."""
    access = load_group_access(ctx, organizer_only=True, allowed_statuses=_OPEN_ONLY)
    reject_unknown_keys(ctx.body, ())

    group_id = access.group["groupId"]
    invite_token, invite_code_hash = invites.create_invite_credentials(group_id)

    try:
        database.update_item(
            "groups",
            {"groupId": group_id},
            "SET inviteCodeHash = :hash",
            condition="#status = :open",
            names={"#status": "status"},
            values={":hash": invite_code_hash, ":open": GROUP_STATUS_OPEN},
        )
    except database.ConditionalCheckFailed as exc:
        raise ApiError(409, "GROUP_NOT_OPEN", "Group is not open") from exc

    return ok({"inviteToken": invite_token})
