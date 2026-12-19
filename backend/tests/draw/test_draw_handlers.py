"""Draw and integrity route coverage (P4-04, P4-05)."""

from __future__ import annotations

import json

import pytest

from handlers import draw as draw_handler
from services import assignments_store, database
from services.context import build_context
from services.errors import ApiError
from tests.conftest import ORGANIZER_SUB, make_event, make_group, make_member


GROUP_ID = "group-draw-handler"
PARTICIPANTS = (ORGANIZER_SUB, "user-b", "user-c", "user-d", "user-e")


def _context(route_key: str, sub: str, group_id: str = GROUP_ID):
    return build_context(make_event(route_key, sub=sub, path_params={"id": group_id}))


def _seed_group(
    *,
    group_id: str = GROUP_ID,
    participants: tuple[str, ...] = PARTICIPANTS,
    owner_sub: str = ORGANIZER_SUB,
    status: str = "OPEN",
    input_version: int = 0,
    draw_version: int = 0,
    exclusions: dict[str, list[str]] | None = None,
) -> None:
    make_group(
        group_id=group_id,
        owner_sub=owner_sub,
        status=status,
        input_version=input_version,
        draw_version=draw_version,
        put_item=True,
    )
    for index, sub in enumerate(participants):
        make_member(
            group_id=group_id,
            user_sub=sub,
            display_name=f"Member {index}",
            exclusions=(exclusions or {}).get(sub, []),
            put_item=True,
        )


def _data(response: dict) -> dict:
    assert response["statusCode"] == 200
    return json.loads(response["body"])["data"]


def test_draw_saves_a_full_matching_and_boolean_only_integrity_report(aws_tables):
    _seed_group(exclusions={ORGANIZER_SUB: ["user-b"]})

    result = _data(draw_handler.handle_draw(_context("POST /groups/{id}/draw", ORGANIZER_SUB)))

    assert result["status"] == "DRAWN"
    assert result["drawVersion"] == 1
    assert set(result) == {"drawVersion", "status", "integrityReport"}
    report = result["integrityReport"]
    assert report["drawVersion"] == 1
    assert report["participantCount"] == len(PARTICIPANTS)
    assert set(report["checks"]) == {
        "noSelfAssignments",
        "exclusionsRespected",
        "everyGiverHasOneRecipient",
        "everyRecipientAppearsOnce",
        "noPartialAssignments",
        "savedAtomically",
    }
    assert all(report["checks"].values())
    assert all(type(value) is bool for value in report["checks"].values())

    assignments = {
        sub: assignments_store.get_own(GROUP_ID, sub, consistent=True)
        for sub in PARTICIPANTS
    }
    assert all(assignments.values())
    recipients = [row["recipientSub"] for row in assignments.values()]
    assert set(recipients) == set(PARTICIPANTS)
    assert len(set(recipients)) == len(PARTICIPANTS)
    assert all(giver != row["recipientSub"] for giver, row in assignments.items())
    assert assignments[ORGANIZER_SUB]["recipientSub"] != "user-b"
    assert {row["drawVersion"] for row in assignments.values()} == {1}

    stored_group = database.get_group(GROUP_ID, consistent=True)
    assert stored_group["status"] == "DRAWN"
    assert stored_group["drawVersion"] == 1
    assert stored_group["integrityReport"] == report


def test_draw_requires_organizer_and_open_group(aws_tables):
    _seed_group()
    with pytest.raises(ApiError) as forbidden:
        draw_handler.handle_draw(_context("POST /groups/{id}/draw", "user-b"))
    assert (forbidden.value.status, forbidden.value.code) == (403, "FORBIDDEN")

    make_group(group_id=GROUP_ID, status="DRAWN", put_item=True)
    with pytest.raises(ApiError) as closed:
        draw_handler.handle_draw(_context("POST /groups/{id}/draw", ORGANIZER_SUB))
    assert (closed.value.status, closed.value.code) == (409, "GROUP_NOT_OPEN")


def test_draw_rejects_too_few_active_members(aws_tables):
    _seed_group(participants=(ORGANIZER_SUB, "user-b"))

    with pytest.raises(ApiError) as error:
        draw_handler.handle_draw(_context("POST /groups/{id}/draw", ORGANIZER_SUB))

    assert (error.value.status, error.value.code) == (422, "NOT_ENOUGH_PARTICIPANTS")
    assert assignments_store.query_all_keys_for_group(GROUP_ID) == []
    assert database.get_group(GROUP_ID, consistent=True)["status"] == "OPEN"


def test_impossible_exclusions_return_generic_error_without_writing_rows(aws_tables):
    participants = (ORGANIZER_SUB, "user-b", "user-c")
    _seed_group(
        participants=participants,
        exclusions={ORGANIZER_SUB: ["user-c"], "user-b": ["user-c"]},
    )

    with pytest.raises(ApiError) as error:
        draw_handler.handle_draw(_context("POST /groups/{id}/draw", ORGANIZER_SUB))

    assert (error.value.status, error.value.code) == (422, "NO_VALID_MATCHING")
    assert "user-c" not in error.value.message
    assert "user-b" not in error.value.message
    assert assignments_store.query_all_keys_for_group(GROUP_ID) == []
    stored_group = database.get_group(GROUP_ID, consistent=True)
    assert stored_group["status"] == "OPEN"
    assert stored_group["drawVersion"] == 0
    assert stored_group["integrityReport"] is None


def test_stale_inputs_cancel_the_whole_draw_transaction(aws_tables, monkeypatch):
    _seed_group(input_version=4)
    original_execute = draw_handler.draw_service.execute_draw_transaction

    def change_inputs_then_draw(**kwargs):
        database.update_item(
            "groups",
            {"groupId": GROUP_ID},
            "SET inputVersion = :new_version",
            values={":new_version": 5},
        )
        return original_execute(**kwargs)

    monkeypatch.setattr(
        draw_handler.draw_service,
        "execute_draw_transaction",
        change_inputs_then_draw,
    )

    with pytest.raises(ApiError) as error:
        draw_handler.handle_draw(_context("POST /groups/{id}/draw", ORGANIZER_SUB))

    assert (error.value.status, error.value.code) == (409, "DRAW_CONFLICT")
    assert assignments_store.query_all_keys_for_group(GROUP_ID) == []
    stored_group = database.get_group(GROUP_ID, consistent=True)
    assert stored_group["status"] == "OPEN"
    assert stored_group["drawVersion"] == 0
    assert stored_group["integrityReport"] is None


def test_integrity_is_available_to_any_active_member_and_never_exposes_extra_fields(aws_tables):
    _seed_group(status="REVEALING")
    private_report = {
        "drawVersion": 2,
        "generatedAt": "2026-12-19T01:02:03Z",
        "participantCount": len(PARTICIPANTS),
        "checks": {
            "noSelfAssignments": True,
            "exclusionsRespected": True,
            "everyGiverHasOneRecipient": True,
            "everyRecipientAppearsOnce": True,
            "noPartialAssignments": True,
            "savedAtomically": True,
            "assignmentMap": {ORGANIZER_SUB: "user-b"},
        },
        "assignmentMap": {ORGANIZER_SUB: "user-b"},
    }
    database.update_item(
        "groups",
        {"groupId": GROUP_ID},
        "SET integrityReport = :report",
        values={":report": private_report},
    )

    result = _data(draw_handler.get_integrity(_context("GET /groups/{id}/integrity", "user-b")))

    assert result["integrityReport"]["drawVersion"] == 2
    assert result["integrityReport"]["checks"] == {
        key: value for key, value in private_report["checks"].items() if key != "assignmentMap"
    }
    assert "assignmentMap" not in result["integrityReport"]


def test_integrity_is_null_before_a_draw_and_hides_it_from_nonmembers(aws_tables):
    _seed_group()
    assert _data(draw_handler.get_integrity(_context("GET /groups/{id}/integrity", "user-b"))) == {
        "integrityReport": None
    }

    with pytest.raises(ApiError) as error:
        draw_handler.get_integrity(_context("GET /groups/{id}/integrity", "outsider"))
    assert (error.value.status, error.value.code) == (404, "NOT_FOUND")
