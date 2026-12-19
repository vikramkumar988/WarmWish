"""P2-12: kindness catalog and completion API tests against moto."""

from __future__ import annotations

import json

import pytest

from app import lambda_handler
from services import database
from services.constants import KINDNESS_CHALLENGES
from tests.conftest import ORGANIZER_SUB, make_event, make_group, make_member


def test_get_kindness_returns_catalog_and_only_callers_completion(aws_tables):
    gid = "9f3a1c2b7d4e8a10"
    database.put_item("groups", make_group(group_id=gid, owner_sub=ORGANIZER_SUB))
    database.put_item(
        "members",
        make_member(group_id=gid, user_sub="caller", kindness_completed=["kc-02"]),
    )
    database.put_item(
        "members",
        make_member(group_id=gid, user_sub="other", kindness_completed=["kc-01"]),
    )

    resp = lambda_handler(make_event("GET /groups/{id}/kindness", "caller", {"id": gid}), None)
    assert resp["statusCode"] == 200
    challenges = json.loads(resp["body"])["data"]["challenges"]
    assert len(challenges) == 8
    assert challenges == [
        {"challengeId": challenge_id, "text": text, "completed": challenge_id == "kc-02"}
        for challenge_id, text in KINDNESS_CHALLENGES.items()
    ]
    assert "other" not in resp["body"]


@pytest.mark.parametrize("status", ["OPEN", "DRAWN", "REVEALING"])
def test_post_kindness_completes_once_and_is_idempotent(aws_tables, status):
    gid = "9f3a1c2b7d4e8a10"
    database.put_item("groups", make_group(group_id=gid, owner_sub=ORGANIZER_SUB, status=status))
    database.put_item("members", make_member(group_id=gid, user_sub="caller"))

    event = make_event(
        "POST /groups/{id}/kindness", "caller", {"id": gid}, {"challengeId": "kc-03"}
    )
    first = lambda_handler(event, None)
    assert first["statusCode"] == 200
    assert json.loads(first["body"])["data"]["kindnessCompleted"] == ["kc-03"]

    repeated = lambda_handler(event, None)
    assert repeated["statusCode"] == 200
    assert json.loads(repeated["body"])["data"]["challengeId"] == "kc-03"
    assert database.get_member(gid, "caller")["kindnessCompleted"] == ["kc-03"]


@pytest.mark.parametrize("body", [{}, {"challengeId": "unknown"}, {"challengeId": 4}, {"challengeId": "kc-01", "userSub": "forged"}])
def test_post_kindness_rejects_invalid_body(aws_tables, body):
    gid = "9f3a1c2b7d4e8a10"
    database.put_item("groups", make_group(group_id=gid, owner_sub=ORGANIZER_SUB))
    database.put_item("members", make_member(group_id=gid, user_sub="caller"))

    resp = lambda_handler(
        make_event("POST /groups/{id}/kindness", "caller", {"id": gid}, body), None
    )
    assert resp["statusCode"] == 400
    assert json.loads(resp["body"])["error"]["code"] == "VALIDATION_ERROR"


def test_kindness_requires_active_membership_and_blocks_completed_writes(aws_tables):
    gid = "9f3a1c2b7d4e8a10"
    database.put_item("groups", make_group(group_id=gid, owner_sub=ORGANIZER_SUB, status="COMPLETED"))
    database.put_item("members", make_member(group_id=gid, user_sub="active"))
    database.put_item("members", make_member(group_id=gid, user_sub="left", memberStatus="WITHDRAWN"))

    write = lambda_handler(
        make_event("POST /groups/{id}/kindness", "active", {"id": gid}, {"challengeId": "kc-01"}),
        None,
    )
    assert write["statusCode"] == 409
    assert json.loads(write["body"])["error"]["code"] == "INVALID_GROUP_STATE"

    for route, body in (
        ("GET /groups/{id}/kindness", None),
        ("POST /groups/{id}/kindness", {"challengeId": "kc-01"}),
    ):
        resp = lambda_handler(make_event(route, "left", {"id": gid}, body), None)
        assert resp["statusCode"] == 404
        assert json.loads(resp["body"])["error"]["code"] == "NOT_FOUND"
