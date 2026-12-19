"""Kindness challenge catalog and completion handlers (P2-12)."""

from __future__ import annotations

from typing import Any

from services import database
from services.authorization import load_group_access
from services.constants import (
    GROUP_STATUS_COMPLETED,
    GROUP_STATUSES,
    KINDNESS_CHALLENGES,
    KINDNESS_CHALLENGE_IDS,
    MEMBER_STATUS_ACTIVE,
)
from services.context import RequestContext
from services.errors import ApiError
from services.responses import ok
from services.validation import reject_unknown_keys

_ALLOWED_WRITE_STATUSES = GROUP_STATUSES - {GROUP_STATUS_COMPLETED}
_POST_FIELDS = frozenset({"challengeId"})


def get_kindness(ctx: RequestContext) -> dict[str, Any]:
    """GET /groups/{id}/kindness — return the catalog and caller completion state."""
    access = load_group_access(ctx)
    completed = set(access.member.get("kindnessCompleted") or [])
    challenges = [
        {"challengeId": challenge_id, "text": text, "completed": challenge_id in completed}
        for challenge_id, text in KINDNESS_CHALLENGES.items()
    ]
    return ok({"challenges": challenges})


def post_kindness(ctx: RequestContext) -> dict[str, Any]:
    """POST /groups/{id}/kindness — mark one catalog challenge complete."""
    access = load_group_access(ctx, allowed_statuses=_ALLOWED_WRITE_STATUSES)
    reject_unknown_keys(ctx.body, _POST_FIELDS)

    challenge_id = ctx.body.get("challengeId")
    if not isinstance(challenge_id, str) or challenge_id not in KINDNESS_CHALLENGE_IDS:
        raise ApiError(
            400,
            "VALIDATION_ERROR",
            "Invalid challengeId",
            details={"challengeId": "must be a catalog challenge ID"},
        )

    group_id = access.group["groupId"]
    caller_sub = access.member["userSub"]
    try:
        updated = database.update_item(
            "members",
            {"groupId": group_id, "userSub": caller_sub},
            "SET kindnessCompleted = list_append(if_not_exists(kindnessCompleted, :empty), :challenge)",
            condition="memberStatus = :active AND NOT contains(kindnessCompleted, :challengeId)",
            values={
                ":empty": [],
                ":challenge": [challenge_id],
                ":challengeId": challenge_id,
                ":active": MEMBER_STATUS_ACTIVE,
            },
        )
    except database.ConditionalCheckFailed as exc:
        fresh = database.get_member(group_id, caller_sub, consistent=True)
        if fresh is None or fresh.get("memberStatus") != MEMBER_STATUS_ACTIVE:
            raise ApiError(404, "NOT_FOUND", "Group not found") from exc
        # Repeating a completion is safe and returns the same completed state.
        if challenge_id in (fresh.get("kindnessCompleted") or []):
            return ok(
                {
                    "challengeId": challenge_id,
                    "completed": True,
                    "kindnessCompleted": fresh.get("kindnessCompleted", []),
                }
            )
        raise

    return ok(
        {
            "challengeId": challenge_id,
            "completed": True,
            "kindnessCompleted": updated.get("kindnessCompleted", [challenge_id]),
        }
    )
