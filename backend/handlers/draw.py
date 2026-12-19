"""Atomic draw and privacy-safe integrity handlers (P4-04, P4-05)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from services import database, draw_service
from services.authorization import load_group_access
from services.constants import GROUP_STATUS_DRAWN, GROUP_STATUS_OPEN
from services.context import RequestContext
from services.errors import ApiError
from services.responses import ok


_INTEGRITY_CHECKS = (
    "noSelfAssignments",
    "exclusionsRespected",
    "everyGiverHasOneRecipient",
    "everyRecipientAppearsOnce",
    "noPartialAssignments",
    "savedAtomically",
)


def handle_draw(ctx: RequestContext) -> dict[str, Any]:
    """POST /groups/{id}/draw — compute, validate and atomically save one full draw."""
    access = load_group_access(
        ctx,
        organizer_only=True,
        allowed_statuses={GROUP_STATUS_OPEN},
        consistent=True,
    )
    group = access.group
    group_id = group["groupId"]
    active = draw_service.active_members(database.list_members(group_id, consistent=True))
    participants = [member["userSub"] for member in active]
    exclusions = draw_service.build_exclusions_map(active)

    expected_draw_version = int(group.get("drawVersion", 0))
    expected_input_version = int(group.get("inputVersion", 0))
    new_draw_version = expected_draw_version + 1
    created_at = database.now_iso()

    assignment, integrity_report = draw_service.compute_and_validate_draw(
        participants,
        exclusions,
        draw_version=new_draw_version,
        generated_at=created_at,
    )
    draw_service.execute_draw_transaction(
        group_id=group_id,
        assignment=assignment,
        integrity_report=integrity_report,
        expected_input_version=expected_input_version,
        expected_draw_version=expected_draw_version,
        new_draw_version=new_draw_version,
        created_at=created_at,
    )

    return ok(
        {
            "drawVersion": new_draw_version,
            "status": GROUP_STATUS_DRAWN,
            "integrityReport": integrity_report,
        }
    )


def _public_integrity_report(raw: Any) -> dict[str, Any] | None:
    """Return only the frozen public report fields, never arbitrary stored data."""
    if not isinstance(raw, Mapping):
        return None
    checks = raw.get("checks")
    if not isinstance(checks, Mapping):
        return None

    try:
        draw_version = int(raw["drawVersion"])
        participant_count = int(raw["participantCount"])
    except (KeyError, TypeError, ValueError):
        return None
    generated_at = raw.get("generatedAt")
    if not isinstance(generated_at, str):
        return None
    if any(type(checks.get(name)) is not bool for name in _INTEGRITY_CHECKS):
        return None

    return {
        "drawVersion": draw_version,
        "generatedAt": generated_at,
        "participantCount": participant_count,
        "checks": {name: checks[name] for name in _INTEGRITY_CHECKS},
    }


def get_integrity(ctx: RequestContext) -> dict[str, Any]:
    """GET /groups/{id}/integrity — report booleans to any ACTIVE member."""
    access = load_group_access(ctx, consistent=True)
    report = _public_integrity_report(access.group.get("integrityReport"))
    return ok({"integrityReport": report})
