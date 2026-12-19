"""Organizer lifecycle handlers: rescue tasks and group completion (P4-08)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from services import database
from services.authorization import load_group_access
from services.constants import GROUP_STATUS_COMPLETED, GROUP_STATUS_REVEALING
from services.context import RequestContext
from services.errors import ApiError
from services.responses import ok

_MAX_RESOLVE_ATTEMPTS = 3


def _format_task(raw: Mapping[str, Any]) -> dict[str, Any]:
    """Allow-list rescue task fields per INTERFACES.md §7."""
    return {
        "taskId": raw["taskId"],
        "type": raw["type"],
        "recipientDisplayName": raw["recipientDisplayName"],
        "status": raw["status"],
        "createdAt": raw["createdAt"],
        "resolvedAt": raw.get("resolvedAt"),
    }


def list_rescue_tasks(ctx: RequestContext) -> dict[str, Any]:
    """GET /groups/{id}/rescue-tasks — organizer-only list of rescue tasks."""
    access = load_group_access(ctx, organizer_only=True, consistent=True)
    raw_tasks = access.group.get("rescueTasks")
    tasks = (
        [_format_task(task) for task in raw_tasks if isinstance(task, Mapping)]
        if isinstance(raw_tasks, list)
        else []
    )
    return ok({"tasks": tasks})


def resolve_rescue_task(ctx: RequestContext) -> dict[str, Any]:
    """POST /groups/{id}/rescue-tasks/{taskId}/resolve — organizer-only, idempotent."""
    task_id = ctx.path_params.get("taskId", "").strip()
    if not task_id:
        raise ApiError(404, "NOT_FOUND", "Rescue task not found")

    for attempt in range(_MAX_RESOLVE_ATTEMPTS):
        access = load_group_access(ctx, organizer_only=True, consistent=True)
        group = access.group
        group_id = group["groupId"]
        raw_tasks = group.get("rescueTasks")
        tasks = list(raw_tasks) if isinstance(raw_tasks, list) else []

        target_idx: int | None = None
        target_task: dict[str, Any] | None = None
        for idx, item in enumerate(tasks):
            if isinstance(item, Mapping) and item.get("taskId") == task_id:
                target_idx = idx
                target_task = dict(item)
                break

        if target_idx is None or target_task is None:
            raise ApiError(404, "NOT_FOUND", "Rescue task not found")

        if target_task.get("status") == "RESOLVED":
            return ok({"task": _format_task(target_task)})

        now = database.now_iso()
        try:
            database.update_item(
                "groups",
                {"groupId": group_id},
                f"SET rescueTasks[{target_idx}].#st = :resolved, "
                f"rescueTasks[{target_idx}].resolvedAt = :now",
                condition=(
                    f"rescueTasks[{target_idx}].taskId = :tid "
                    f"AND rescueTasks[{target_idx}].#st = :open"
                ),
                names={"#st": "status"},
                values={
                    ":resolved": "RESOLVED",
                    ":now": now,
                    ":tid": task_id,
                    ":open": "OPEN",
                },
            )
            target_task["status"] = "RESOLVED"
            target_task["resolvedAt"] = now
            return ok({"task": _format_task(target_task)})
        except database.ConditionalCheckFailed:
            if attempt == _MAX_RESOLVE_ATTEMPTS - 1:
                raise ApiError(
                    409,
                    "DRAW_CONFLICT",
                    "Group state changed while resolving rescue task; please retry",
                ) from None

    raise ApiError(  # pragma: no cover
        409,
        "DRAW_CONFLICT",
        "Group state changed while resolving rescue task; please retry",
    )


def complete_group(ctx: RequestContext) -> dict[str, Any]:
    """POST /groups/{id}/complete — organizer-only transition REVEALING -> COMPLETED."""
    access = load_group_access(
        ctx,
        organizer_only=True,
        allowed_statuses={GROUP_STATUS_REVEALING},
        consistent=True,
    )
    group_id = access.group["groupId"]
    try:
        database.update_item(
            "groups",
            {"groupId": group_id},
            "SET #s = :completed",
            condition="#s = :revealing",
            names={"#s": "status"},
            values={
                ":completed": GROUP_STATUS_COMPLETED,
                ":revealing": GROUP_STATUS_REVEALING,
            },
        )
    except database.ConditionalCheckFailed:
        raise ApiError(
            409,
            "INVALID_GROUP_STATE",
            "Action is not allowed in the current group state",
        ) from None

    return ok({"status": GROUP_STATUS_COMPLETED})
