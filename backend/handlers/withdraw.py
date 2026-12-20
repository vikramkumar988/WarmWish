"""Withdrawal handler across OPEN, DRAWN, and REVEALING states (P4-07)."""

from __future__ import annotations

from typing import Any

from services import assignments_store, database, draw_service
from services.authorization import load_group_access
from services.constants import (
    GROUP_STATUS_COMPLETED,
    GROUP_STATUS_DRAWN,
    GROUP_STATUS_OPEN,
    GROUP_STATUS_REVEALING,
    MEMBER_STATUS_ACTIVE,
    MEMBER_STATUS_ACTIVE,
    MEMBER_STATUS_WITHDRAWN,
    MIN_PARTICIPANTS,
)
from services.context import RequestContext
from services.errors import ApiError
from services.responses import ok

_MAX_ATTEMPTS = 4  # 1 initial attempt + up to 3 retries on TransactionCanceled


def _draw_conflict() -> ApiError:
    return ApiError(409, "DRAW_CONFLICT", "Group state changed during withdrawal; please retry")


def _withdraw_member_action(group_id: str, sub: str) -> dict[str, Any]:
    return {
        "op": "update",
        "table": "members",
        "key": {"groupId": group_id, "userSub": sub},
        "update": "SET memberStatus = :withdrawn",
        "condition": "memberStatus = :active",
        "values": {
            ":withdrawn": MEMBER_STATUS_WITHDRAWN,
            ":active": MEMBER_STATUS_ACTIVE,
        },
    }


def _withdraw_while_open(group: dict[str, Any], sub: str) -> dict[str, Any]:
    group_id = group["groupId"]
    expected_iv = int(group.get("inputVersion", 0))
    draw_version = int(group.get("drawVersion", 0))

    database.transact_write(
        [
            _withdraw_member_action(group_id, sub),
            {
                "op": "update",
                "table": "groups",
                "key": {"groupId": group_id},
                "update": "SET inputVersion = :new_iv",
                "condition": "#s = :open AND inputVersion = :iv",
                "names": {"#s": "status"},
                "values": {
                    ":new_iv": expected_iv + 1,
                    ":open": GROUP_STATUS_OPEN,
                    ":iv": expected_iv,
                },
            },
        ]
    )
    return {
        "outcome": "REMOVED_BEFORE_DRAW",
        "groupStatus": GROUP_STATUS_OPEN,
        "drawVersion": draw_version,
    }


def _withdraw_while_drawn(group: dict[str, Any], sub: str) -> dict[str, Any]:
    group_id = group["groupId"]
    expected_dv = int(group.get("drawVersion", 0))
    new_dv = expected_dv + 1
    expected_iv = int(group.get("inputVersion", 0))
    now = database.now_iso()

    all_members = database.list_members(group_id, consistent=True)
    remaining = [
        member
        for member in draw_service.active_members(all_members)
        if member["userSub"] != sub
    ]

    can_redraw = len(remaining) >= MIN_PARTICIPANTS
    assignment: dict[str, str] | None = None
    integrity_report: dict[str, Any] | None = None

    if can_redraw:
        participants = [member["userSub"] for member in remaining]
        exclusions = draw_service.build_exclusions_map(remaining)
        try:
            assignment, integrity_report = draw_service.compute_and_validate_draw(
                participants,
                exclusions,
                draw_version=new_dv,
                generated_at=now,
            )
        except ApiError as exc:
            if exc.code in {"NO_VALID_MATCHING", "NOT_ENOUGH_PARTICIPANTS"}:
                can_redraw = False
            else:
                raise

    if can_redraw and assignment is not None and integrity_report is not None:
        actions: list[dict[str, Any]] = [_withdraw_member_action(group_id, sub)]
        actions.extend(
            assignments_store.build_put_item(
                group_id=group_id,
                giver_sub=giver_sub,
                recipient_sub=recipient_sub,
                draw_version=new_dv,
                created_at=now,
            )
            for giver_sub, recipient_sub in assignment.items()
        )
        actions.append(assignments_store.build_delete_item(group_id, sub))
        actions.append(
            {
                "op": "update",
                "table": "groups",
                "key": {"groupId": group_id},
                "update": "SET drawVersion = :new_dv, integrityReport = :report",
                "condition": "#s = :drawn AND drawVersion = :dv",
                "names": {"#s": "status"},
                "values": {
                    ":new_dv": new_dv,
                    ":report": integrity_report,
                    ":drawn": GROUP_STATUS_DRAWN,
                    ":dv": expected_dv,
                },
            }
        )
        database.transact_write(actions)
        return {
            "outcome": "REDRAWN",
            "groupStatus": GROUP_STATUS_DRAWN,
            "drawVersion": new_dv,
        }

    # Fallback (D-12): no valid redraw exists -> delete all assignments and reopen group.
    old_keys = assignments_store.query_all_keys_for_group(group_id, consistent=True)
    actions = [_withdraw_member_action(group_id, sub)]
    actions.extend(
        assignments_store.build_delete_item(group_id, key["giverSub"])
        for key in old_keys
    )
    actions.append(
        {
            "op": "update",
            "table": "groups",
            "key": {"groupId": group_id},
            "update": (
                "SET #s = :open, drawVersion = :new_dv, "
                "integrityReport = :null_val, inputVersion = :new_iv"
            ),
            "condition": "#s = :drawn AND drawVersion = :dv",
            "names": {"#s": "status"},
            "values": {
                ":open": GROUP_STATUS_OPEN,
                ":new_dv": new_dv,
                ":null_val": None,
                ":new_iv": expected_iv + 1,
                ":drawn": GROUP_STATUS_DRAWN,
                ":dv": expected_dv,
            },
        }
    )
    database.transact_write(actions)
    return {
        "outcome": "DRAW_INVALIDATED",
        "groupStatus": GROUP_STATUS_OPEN,
        "drawVersion": new_dv,
    }


def _withdraw_while_revealing(group: dict[str, Any], sub: str) -> dict[str, Any]:
    group_id = group["groupId"]
    draw_version = int(group.get("drawVersion", 0))
    now = database.now_iso()

    # Assignments are frozen in REVEALING; read only the leaver's own row to see
    # if an ACTIVE recipient lost their Santa.
    new_tasks: list[dict[str, Any]] = []
    leaver_assignment = assignments_store.get_own(group_id, sub, consistent=True)
    if leaver_assignment is not None:
        recipient_sub = leaver_assignment.get("recipientSub")
        if isinstance(recipient_sub, str) and recipient_sub:
            recipient = database.get_member(group_id, recipient_sub, consistent=True)
            if (
                recipient is not None
                and recipient.get("memberStatus") == MEMBER_STATUS_ACTIVE
                and isinstance(recipient.get("displayName"), str)
            ):
                new_tasks.append(
                    {
                        "taskId": database.new_id("t_"),
                        "type": "ORPHANED_RECIPIENT",
                        "recipientDisplayName": recipient["displayName"],
                        "status": "OPEN",
                        "createdAt": now,
                        "resolvedAt": None,
                    }
                )

    raw_tasks = group.get("rescueTasks")
    existing_tasks = list(raw_tasks) if isinstance(raw_tasks, list) else []
    updated_tasks = existing_tasks + new_tasks

    if "rescueTasks" in group and isinstance(raw_tasks, list):
        group_condition = "#s = :revealing AND size(rescueTasks) = :expected_len"
        group_values: dict[str, Any] = {
            ":tasks": updated_tasks,
            ":revealing": GROUP_STATUS_REVEALING,
            ":expected_len": len(existing_tasks),
        }
    else:
        group_condition = "#s = :revealing AND attribute_not_exists(rescueTasks)"
        group_values = {
            ":tasks": updated_tasks,
            ":revealing": GROUP_STATUS_REVEALING,
        }

    database.transact_write(
        [
            _withdraw_member_action(group_id, sub),
            {
                "op": "update",
                "table": "groups",
                "key": {"groupId": group_id},
                "update": "SET rescueTasks = :tasks",
                "condition": group_condition,
                "names": {"#s": "status"},
                "values": group_values,
            },
        ]
    )
    return {
        "outcome": "FROZEN_RESCUE_CREATED",
        "groupStatus": GROUP_STATUS_REVEALING,
        "drawVersion": draw_version,
    }


def handle_withdraw(ctx: RequestContext) -> dict[str, Any]:
    """POST /groups/{id}/withdraw — remove caller and handle draw/rescue lifecycle."""
    for attempt in range(_MAX_ATTEMPTS):
        access = load_group_access(ctx, consistent=True)
        if access.group.get("status") == GROUP_STATUS_COMPLETED:
            try:
                database.transact_write([_withdraw_member_action(access.group["groupId"], access.member["userSub"])])
            except database.TransactionCanceled:
                raise _draw_conflict() from None
            return ok({"outcome": "LEFT_COMPLETED", "groupStatus": GROUP_STATUS_COMPLETED})
        if access.is_organizer:
            raise ApiError(
                409,
                "ORGANIZER_CANNOT_WITHDRAW",
                "The group organizer cannot withdraw from the group",
            )

        group = access.group
        status = group.get("status")
        sub = access.member["userSub"]

        if status == GROUP_STATUS_COMPLETED or status not in {
            GROUP_STATUS_OPEN,
            GROUP_STATUS_DRAWN,
            GROUP_STATUS_REVEALING,
        }:
            raise ApiError(
                409,
                "INVALID_GROUP_STATE",
                "Cannot withdraw in the current group state",
            )

        try:
            if status == GROUP_STATUS_OPEN:
                result = _withdraw_while_open(group, sub)
            elif status == GROUP_STATUS_DRAWN:
                result = _withdraw_while_drawn(group, sub)
            else:
                result = _withdraw_while_revealing(group, sub)
            return ok(result)
        except database.TransactionCanceled:
            if attempt == _MAX_ATTEMPTS - 1:
                raise _draw_conflict() from None

    raise _draw_conflict()  # pragma: no cover
