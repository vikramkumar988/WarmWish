"""Private kindness tasks and completion progress."""

from __future__ import annotations

import re
from typing import Any

from services import database
from services.authorization import load_group_access
from services.constants import GROUP_STATUS_COMPLETED, GROUP_STATUSES, KINDNESS_CHALLENGES, MEMBER_STATUS_ACTIVE
from services.context import RequestContext
from services.errors import ApiError
from services.responses import ok
from services.validation import reject_unknown_keys

_WRITE_STATUSES = GROUP_STATUSES - {GROUP_STATUS_COMPLETED}
_CUSTOM_ID = re.compile(r"custom-[0-9a-f]{32}")
_DEFAULT_TASKS = [{"id": key, "title": title} for key, title in KINDNESS_CHALLENGES.items()]


def _tasks(member: dict[str, Any]) -> list[dict[str, str]]:
    return member.get("kindnessTasks", _DEFAULT_TASKS)


def _state(member: dict[str, Any]) -> dict[str, Any]:
    tasks = _tasks(member)
    completed = set(member.get("kindnessCompleted") or [])
    return {
        "challenges": [
            {"challengeId": task["id"], "text": task["title"], "completed": task["id"] in completed}
            for task in tasks
        ],
        "completedChallengeIds": [task["id"] for task in tasks if task["id"] in completed],
        "version": int(member.get("kindnessListVersion", 0)),
    }


def get_kindness(ctx: RequestContext) -> dict[str, Any]:
    access = load_group_access(ctx, consistent=True)
    return ok(_state(access.member))


def put_kindness(ctx: RequestContext) -> dict[str, Any]:
    access = load_group_access(ctx, allowed_statuses=_WRITE_STATUSES, consistent=True)
    reject_unknown_keys(ctx.body, {"tasks", "version"})
    tasks, version = ctx.body.get("tasks"), ctx.body.get("version")
    if not isinstance(tasks, list) or len(tasks) > 50 or type(version) is not int or version < 0:
        raise ApiError(400, "VALIDATION_ERROR", "Provide up to 50 tasks and a valid version")
    clean = []
    seen = set()
    for task in tasks:
        if not isinstance(task, dict) or set(task) != {"id", "title"}:
            raise ApiError(400, "VALIDATION_ERROR", "Each task needs an id and title")
        key, title = task["id"], task["title"]
        if not isinstance(key, str) or (key not in KINDNESS_CHALLENGES and not _CUSTOM_ID.fullmatch(key)):
            raise ApiError(400, "VALIDATION_ERROR", "Invalid task id")
        if key in seen or not isinstance(title, str) or not 1 <= len(title.strip()) <= 120:
            raise ApiError(400, "VALIDATION_ERROR", "Task titles must be 1–120 characters and IDs unique")
        seen.add(key)
        clean.append({"id": key, "title": title.strip()})
    condition = "attribute_not_exists(kindnessListVersion)" if version == 0 else "kindnessListVersion = :version"
    values = {":tasks": clean, ":next": version + 1, ":active": MEMBER_STATUS_ACTIVE}
    if version:
        values[":version"] = version
    try:
        updated = database.update_item(
            "members", {"groupId": access.group["groupId"], "userSub": access.member["userSub"]},
            "SET kindnessTasks = :tasks, kindnessListVersion = :next",
            condition=f"memberStatus = :active AND {condition}", values=values,
        )
    except database.ConditionalCheckFailed:
        raise ApiError(409, "KINDNESS_CONFLICT", "Your list changed. Refresh and try again.") from None
    return ok(_state(updated))


def post_kindness(ctx: RequestContext) -> dict[str, Any]:
    access = load_group_access(ctx, allowed_statuses=_WRITE_STATUSES, consistent=True)
    reject_unknown_keys(ctx.body, {"challengeId"})
    challenge_id = ctx.body.get("challengeId")
    if not isinstance(challenge_id, str) or challenge_id not in {task["id"] for task in _tasks(access.member)}:
        raise ApiError(400, "VALIDATION_ERROR", "Invalid challengeId")
    group_id, caller_sub = access.group["groupId"], access.member["userSub"]
    try:
        updated = database.update_item(
            "members", {"groupId": group_id, "userSub": caller_sub},
            "SET kindnessCompleted = list_append(if_not_exists(kindnessCompleted, :empty), :challenge)",
            condition="memberStatus = :active AND NOT contains(kindnessCompleted, :challengeId)",
            values={":empty": [], ":challenge": [challenge_id], ":challengeId": challenge_id, ":active": MEMBER_STATUS_ACTIVE},
        )
    except database.ConditionalCheckFailed:
        updated = database.get_member(group_id, caller_sub, consistent=True)
        if not updated or updated.get("memberStatus") != MEMBER_STATUS_ACTIVE or challenge_id not in (updated.get("kindnessCompleted") or []):
            raise ApiError(404, "NOT_FOUND", "Group not found") from None
    return ok({"challengeId": challenge_id, "completed": True, "kindnessCompleted": updated.get("kindnessCompleted", [])})
