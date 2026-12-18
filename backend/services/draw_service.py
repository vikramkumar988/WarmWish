"""Draw orchestration helpers shared by draw and withdraw handlers (D-22, D-23, D-24, D-25)."""

from __future__ import annotations

import random
from collections.abc import Collection, Mapping, Sequence
from typing import Any

from services import assignments_store, database
from services.constants import (
    GROUP_STATUS_DRAWN,
    GROUP_STATUS_OPEN,
    MEMBER_STATUS_ACTIVE,
    MIN_PARTICIPANTS,
)
from services.errors import ApiError
from services.matching import (
    InvalidMatchingInput,
    NoValidMatching,
    compute_matching,
    validate_matching,
)


def active_members(members: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Return only ACTIVE member items as plain dicts."""
    return [dict(m) for m in members if m.get("memberStatus") == MEMBER_STATUS_ACTIVE]


def build_exclusions_map(members: Sequence[Mapping[str, Any]]) -> dict[str, set[str]]:
    """Build {giverSub: set(excludedRecipientSubs)} from member items."""
    return {
        str(m["userSub"]): {str(sub) for sub in (m.get("exclusions") or ())}
        for m in members
    }


def build_integrity_report(
    *,
    draw_version: int,
    generated_at: str,
    participant_count: int,
    checks: Mapping[str, bool],
    assignment_count: int,
    saved_atomically: bool = True,
) -> dict[str, Any]:
    """Build the boolean-only Draw Integrity report (D-25, INTERFACES.md §6)."""
    no_partial = assignment_count == participant_count
    if not checks.get("allPassed") or not no_partial:
        raise ApiError(500, "INTERNAL_ERROR", "Draw validation failed")

    return {
        "drawVersion": draw_version,
        "generatedAt": generated_at,
        "participantCount": participant_count,
        "checks": {
            "noSelfAssignments": bool(checks["noSelfAssignments"]),
            "exclusionsRespected": bool(checks["exclusionsRespected"]),
            "everyGiverHasOneRecipient": bool(checks["everyGiverHasOneRecipient"]),
            "everyRecipientAppearsOnce": bool(checks["everyRecipientAppearsOnce"]),
            "noPartialAssignments": no_partial,
            "savedAtomically": bool(saved_atomically),
        },
    }


def compute_and_validate_draw(
    participants: Sequence[str],
    exclusions: Mapping[str, Collection[str]],
    *,
    draw_version: int,
    generated_at: str,
    rng: random.Random | None = None,
) -> tuple[dict[str, str], dict[str, Any]]:
    """Compute a matching, independently validate it, and return (assignment, integrityReport)."""
    if len(participants) < MIN_PARTICIPANTS:
        raise ApiError(
            422,
            "NOT_ENOUGH_PARTICIPANTS",
            f"At least {MIN_PARTICIPANTS} active participants are required for a draw",
        )

    try:
        assignment = compute_matching(participants, exclusions, rng=rng)
    except NoValidMatching as exc:
        raise ApiError(
            422,
            "NO_VALID_MATCHING",
            "Exclusions make a valid Secret Santa draw impossible",
        ) from exc
    except InvalidMatchingInput as exc:
        raise ApiError(422, "NOT_ENOUGH_PARTICIPANTS", "Invalid participants for draw") from exc

    checks = validate_matching(participants, exclusions, assignment)
    report = build_integrity_report(
        draw_version=draw_version,
        generated_at=generated_at,
        participant_count=len(participants),
        checks=checks,
        assignment_count=len(assignment),
        saved_atomically=True,
    )
    return assignment, report


def execute_draw_transaction(
    *,
    group_id: str,
    assignment: Mapping[str, str],
    integrity_report: Mapping[str, Any],
    expected_input_version: int,
    expected_draw_version: int,
    new_draw_version: int,
    created_at: str,
) -> None:
    """Atomically write all assignment rows and transition group OPEN -> DRAWN."""
    actions: list[dict[str, Any]] = [
        assignments_store.build_put_item(
            group_id=group_id,
            giver_sub=giver_sub,
            recipient_sub=recipient_sub,
            draw_version=new_draw_version,
            created_at=created_at,
        )
        for giver_sub, recipient_sub in assignment.items()
    ]
    actions.append(
        {
            "op": "update",
            "table": "groups",
            "key": {"groupId": group_id},
            "update": "SET #s = :drawn, drawVersion = :new_dv, integrityReport = :report",
            "condition": "#s = :open AND inputVersion = :iv AND drawVersion = :dv",
            "names": {"#s": "status"},
            "values": {
                ":drawn": GROUP_STATUS_DRAWN,
                ":new_dv": new_draw_version,
                ":report": dict(integrity_report),
                ":open": GROUP_STATUS_OPEN,
                ":iv": expected_input_version,
                ":dv": expected_draw_version,
            },
        }
    )

    try:
        database.transact_write(actions)
    except database.TransactionCanceled as exc:
        raise ApiError(
            409,
            "DRAW_CONFLICT",
            "Group state changed during draw; please retry",
        ) from exc
