"""Unit tests for M1 helpers: assignments_store.py and draw_service.py (P4-03)."""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from services import assignments_store, database, draw_service
from services.constants import (
    GROUP_STATUS_DRAWN,
    GROUP_STATUS_OPEN,
    MEMBER_STATUS_ACTIVE,
    MEMBER_STATUS_WITHDRAWN,
)
from services.errors import ApiError
from tests.conftest import make_group, make_member


def test_assignments_store_put_get_own_query_keys_and_delete(aws_tables):
    gid = "grp-1"
    other_gid = "grp-other"
    now = "2026-12-18T12:00:00Z"

    database.transact_write(
        [
            assignments_store.build_put_item(gid, "u1", "u2", 1, now),
            assignments_store.build_put_item(gid, "u2", "u3", 1, now),
            assignments_store.build_put_item(gid, "u3", "u1", 1, now),
            assignments_store.build_put_item(other_gid, "u9", "u8", 1, now),
        ]
    )

    own = assignments_store.get_own(gid, "u1", consistent=True)
    assert own == {
        "groupId": gid,
        "giverSub": "u1",
        "recipientSub": "u2",
        "drawVersion": 1,
        "createdAt": now,
    }
    assert assignments_store.get_own(gid, "missing-user") is None

    keys = assignments_store.query_all_keys_for_group(gid)
    assert sorted(keys, key=lambda k: k["giverSub"]) == [
        {"groupId": gid, "giverSub": "u1"},
        {"groupId": gid, "giverSub": "u2"},
        {"groupId": gid, "giverSub": "u3"},
    ]
    assert all("recipientSub" not in k for k in keys)

    database.transact_write([assignments_store.build_delete_item(gid, "u2")])
    assert assignments_store.get_own(gid, "u2", consistent=True) is None
    assert len(assignments_store.query_all_keys_for_group(gid)) == 2


def test_only_assignments_store_and_database_reference_assignments_table():
    backend_dir = Path(__file__).resolve().parents[2]
    for folder in ("services", "handlers"):
        for path in (backend_dir / folder).glob("*.py"):
            if path.name in {"assignments_store.py", "database.py"}:
                continue
            text = path.read_text(encoding="utf-8")
            assert "ASSIGNMENTS_TABLE" not in text, f"{path} must not reference ASSIGNMENTS_TABLE"
            assert 'table_names()["assignments"]' not in text, (
                f"{path} must not access assignments table directly"
            )


def test_active_members_and_build_exclusions_map():
    members = [
        {"userSub": "u1", "memberStatus": MEMBER_STATUS_ACTIVE, "exclusions": ["u2"]},
        {"userSub": "u2", "memberStatus": MEMBER_STATUS_WITHDRAWN, "exclusions": ["u3"]},
        {"userSub": "u3", "memberStatus": MEMBER_STATUS_ACTIVE, "exclusions": []},
    ]
    active = draw_service.active_members(members)
    assert [m["userSub"] for m in active] == ["u1", "u3"]

    excl = draw_service.build_exclusions_map(active)
    assert excl == {"u1": {"u2"}, "u3": set()}


def test_compute_and_validate_draw_errors_and_success(monkeypatch):
    with pytest.raises(ApiError) as exc_low:
        draw_service.compute_and_validate_draw(
            ["u1", "u2"], {}, draw_version=1, generated_at="2026-12-18T12:00:00Z"
        )
    assert exc_low.value.status == 422
    assert exc_low.value.code == "NOT_ENOUGH_PARTICIPANTS"

    with pytest.raises(ApiError) as exc_imp:
        draw_service.compute_and_validate_draw(
            ["alice-secret", "bob-secret", "carol-secret"],
            {"alice-secret": ["carol-secret"], "bob-secret": ["carol-secret"]},
            draw_version=1,
            generated_at="2026-12-18T12:00:00Z",
        )
    assert exc_imp.value.status == 422
    assert exc_imp.value.code == "NO_VALID_MATCHING"
    assert "alice-secret" not in exc_imp.value.message
    assert "carol-secret" not in exc_imp.value.message

    assignment, report = draw_service.compute_and_validate_draw(
        ["u1", "u2", "u3", "u4"],
        {"u1": ["u2"]},
        draw_version=1,
        generated_at="2026-12-18T12:00:00Z",
        rng=random.Random(42),
    )
    assert len(assignment) == 4
    assert assignment["u1"] != "u2"
    assert report == {
        "drawVersion": 1,
        "generatedAt": "2026-12-18T12:00:00Z",
        "participantCount": 4,
        "checks": {
            "noSelfAssignments": True,
            "exclusionsRespected": True,
            "everyGiverHasOneRecipient": True,
            "everyRecipientAppearsOnce": True,
            "noPartialAssignments": True,
            "savedAtomically": True,
        },
    }

    monkeypatch.setattr(
        draw_service,
        "validate_matching",
        lambda *_args, **_kwargs: {
            "noSelfAssignments": False,
            "exclusionsRespected": True,
            "everyGiverHasOneRecipient": True,
            "everyRecipientAppearsOnce": True,
            "allPassed": False,
        },
    )
    with pytest.raises(ApiError) as exc_val:
        draw_service.compute_and_validate_draw(
            ["u1", "u2", "u3"],
            {},
            draw_version=1,
            generated_at="2026-12-18T12:00:00Z",
        )
    assert exc_val.value.status == 500
    assert exc_val.value.code == "INTERNAL_ERROR"


def test_execute_draw_transaction_commits_atomically_and_detects_conflict(aws_tables):
    gid = "grp-draw-1"
    make_group(group_id=gid, status=GROUP_STATUS_OPEN, input_version=2, draw_version=0, put_item=True)
    for sub in ("u1", "u2", "u3"):
        make_member(group_id=gid, user_sub=sub, put_item=True)

    now = "2026-12-18T12:05:00Z"
    assignment, report = draw_service.compute_and_validate_draw(
        ["u1", "u2", "u3"], {}, draw_version=1, generated_at=now, rng=random.Random(1)
    )

    # Stale input_version -> 409 DRAW_CONFLICT and zero rows written
    with pytest.raises(ApiError) as conflict:
        draw_service.execute_draw_transaction(
            group_id=gid,
            assignment=assignment,
            integrity_report=report,
            expected_input_version=1,
            expected_draw_version=0,
            new_draw_version=1,
            created_at=now,
        )
    assert conflict.value.status == 409
    assert conflict.value.code == "DRAW_CONFLICT"
    assert assignments_store.query_all_keys_for_group(gid) == []
    assert database.get_group(gid, consistent=True)["status"] == GROUP_STATUS_OPEN

    # Matching input_version -> commits all 3 rows + updates group
    draw_service.execute_draw_transaction(
        group_id=gid,
        assignment=assignment,
        integrity_report=report,
        expected_input_version=2,
        expected_draw_version=0,
        new_draw_version=1,
        created_at=now,
    )
    group = database.get_group(gid, consistent=True)
    assert group["status"] == GROUP_STATUS_DRAWN
    assert group["drawVersion"] == 1
    assert group["integrityReport"] == report
    assert len(assignments_store.query_all_keys_for_group(gid)) == 3
