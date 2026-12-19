"""Member exclusions handler (P2-09)."""

from __future__ import annotations

from typing import Any

from services import database, refs
from services.authorization import load_group_access
from services.constants import (
    EXCLUSIONS_MAX,
    GROUP_STATUS_OPEN,
    MEMBER_STATUS_ACTIVE,
)
from services.context import RequestContext
from services.errors import ApiError
from services.responses import ok
from services.validation import reject_unknown_keys, require_list_of_text

_EXCLUSION_FIELDS = frozenset({"excludedMemberRefs"})
_OPEN_ONLY = frozenset({GROUP_STATUS_OPEN})


def _map_exclusions_cancellation(exc: database.TransactionCanceled) -> ApiError:
    reasons = exc.reasons
    if len(reasons) > 0 and reasons[0] == "ConditionalCheckFailed":
        return ApiError(404, "NOT_FOUND", "Group not found")
    if len(reasons) > 1 and reasons[1] == "ConditionalCheckFailed":
        return ApiError(409, "GROUP_NOT_OPEN", "Group is not open")
    raise exc


def put_exclusions(ctx: RequestContext) -> dict[str, Any]:
    """PUT /groups/{id}/exclusions — replace caller's directed exclusions while OPEN."""
    access = load_group_access(ctx, allowed_statuses=_OPEN_ONLY)
    reject_unknown_keys(ctx.body, _EXCLUSION_FIELDS)

    cleaned_refs = require_list_of_text(
        ctx.body.get("excludedMemberRefs"),
        max_items=EXCLUSIONS_MAX,
        item_min=1,
        item_max=64,
        field="excludedMemberRefs",
    )

    if len(set(cleaned_refs)) != len(cleaned_refs):
        raise ApiError(
            400,
            "VALIDATION_ERROR",
            "Invalid excludedMemberRefs",
            details={"excludedMemberRefs": "must not contain duplicates"},
        )

    group_id = access.group["groupId"]
    caller_sub = access.member["userSub"]
    caller_ref = refs.member_ref(group_id, caller_sub)

    members = database.list_members(group_id, consistent=True)
    active_ref_to_sub = {
        refs.member_ref(group_id, m["userSub"]): m["userSub"]
        for m in members
        if m.get("memberStatus") == MEMBER_STATUS_ACTIVE
    }

    excluded_subs: list[str] = []
    for ref in cleaned_refs:
        if ref == caller_ref:
            raise ApiError(
                400,
                "VALIDATION_ERROR",
                "Invalid excludedMemberRefs",
                details={"excludedMemberRefs": "cannot exclude yourself"},
            )
        target_sub = active_ref_to_sub.get(ref)
        if target_sub is None:
            raise ApiError(
                400,
                "VALIDATION_ERROR",
                "Invalid excludedMemberRefs",
                details={"excludedMemberRefs": "contains unknown memberRef"},
            )
        excluded_subs.append(target_sub)

    try:
        database.transact_write(
            [
                {
                    "op": "update",
                    "table": "members",
                    "key": {"groupId": group_id, "userSub": caller_sub},
                    "update": "SET exclusions = :exclusions",
                    "condition": "memberStatus = :active",
                    "values": {
                        ":exclusions": excluded_subs,
                        ":active": MEMBER_STATUS_ACTIVE,
                    },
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
        raise _map_exclusions_cancellation(exc) from exc

    return ok({"exclusions": cleaned_refs})
