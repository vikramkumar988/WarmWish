"""P2-10: update_settings and rotate_invite tests against moto."""

from __future__ import annotations

import json

import pytest

from app import lambda_handler
from services import database, invites
from services.constants import CROCKFORD_BASE32_ALPHABET, INVITE_CODE_LENGTH
from tests.conftest import ORGANIZER_SUB, make_event, make_group, make_member


def test_update_settings_full_and_partial_merges(aws_tables):
    gid = "9f3a1c2b7d4e8a10"
    database.put_item(
        "groups",
        make_group(
            group_id=gid,
            owner_sub=ORGANIZER_SUB,
            group_name="Hostel Secret Santa",
            budget_min=300,
            budget_max=500,
            status="OPEN",
        ),
    )
    database.put_item("members", make_member(group_id=gid, user_sub=ORGANIZER_SUB))
    database.put_item("members", make_member(group_id=gid, user_sub="user-2", display_name="Ravi"))

    resp = lambda_handler(
        make_event(
            "PUT /groups/{id}/settings",
            ORGANIZER_SUB,
            path_params={"id": gid},
            body={"groupName": "  Winter\x00 Circle  "},
        ),
        None,
    )
    assert resp["statusCode"] == 200
    group = json.loads(resp["body"])["data"]["group"]
    assert group["groupName"] == "Winter Circle"
    assert group["budgetMin"] == 300
    assert group["budgetMax"] == 500
    assert group["memberCount"] == 2
    assert group["isOrganizer"] is True
    assert group["openRescueTasks"] == 0

    budget_resp = lambda_handler(
        make_event(
            "PUT /groups/{id}/settings",
            ORGANIZER_SUB,
            path_params={"id": gid},
            body={"budgetMin": 400, "budgetMax": 1000},
        ),
        None,
    )
    assert budget_resp["statusCode"] == 200
    updated = json.loads(budget_resp["body"])["data"]["group"]
    assert updated["groupName"] == "Winter Circle"
    assert updated["budgetMin"] == 400
    assert updated["budgetMax"] == 1000

    stored = database.get_group(gid)
    assert stored["groupName"] == "Winter Circle"
    assert stored["budgetMin"] == 400
    assert stored["budgetMax"] == 1000


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"budgetMin": 600},
        {"budgetMax": 200},
        {"budgetMin": 600, "budgetMax": 400},
        {"budgetMin": -1},
        {"budgetMax": 100001},
        {"budgetMin": True},
        {"groupName": "ab"},
        {"groupName": "x" * 61},
        {"groupName": "Winter", "status": "DRAWN"},
    ],
)
def test_update_settings_validation_and_merged_bounds(aws_tables, body):
    gid = "9f3a1c2b7d4e8a10"
    database.put_item(
        "groups",
        make_group(group_id=gid, owner_sub=ORGANIZER_SUB, budget_min=300, budget_max=500),
    )
    database.put_item("members", make_member(group_id=gid, user_sub=ORGANIZER_SUB))

    resp = lambda_handler(
        make_event("PUT /groups/{id}/settings", ORGANIZER_SUB, path_params={"id": gid}, body=body),
        None,
    )
    assert resp["statusCode"] == 400
    assert json.loads(resp["body"])["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize("status", ["DRAWN", "REVEALING", "COMPLETED"])
def test_update_settings_auth_and_status_guards(aws_tables, status):
    gid = "9f3a1c2b7d4e8a10"
    database.put_item("groups", make_group(group_id=gid, owner_sub=ORGANIZER_SUB, status=status))
    database.put_item("members", make_member(group_id=gid, user_sub=ORGANIZER_SUB))
    database.put_item("members", make_member(group_id=gid, user_sub="user-2"))
    database.put_item(
        "members",
        make_member(group_id=gid, user_sub="user-left", memberStatus="WITHDRAWN"),
    )

    state_resp = lambda_handler(
        make_event(
            "PUT /groups/{id}/settings",
            ORGANIZER_SUB,
            path_params={"id": gid},
            body={"groupName": "Updated"},
        ),
        None,
    )
    assert state_resp["statusCode"] == 409
    assert json.loads(state_resp["body"])["error"]["code"] == "GROUP_NOT_OPEN"

    forbidden_resp = lambda_handler(
        make_event(
            "PUT /groups/{id}/settings",
            "user-2",
            path_params={"id": gid},
            body={"groupName": "Updated"},
        ),
        None,
    )
    assert forbidden_resp["statusCode"] == 403
    assert json.loads(forbidden_resp["body"])["error"]["code"] == "FORBIDDEN"

    for bad_sub in ("stranger", "user-left"):
        missing_resp = lambda_handler(
            make_event(
                "PUT /groups/{id}/settings",
                bad_sub,
                path_params={"id": gid},
                body={"groupName": "Updated"},
            ),
            None,
        )
        assert missing_resp["statusCode"] == 404
        assert json.loads(missing_resp["body"])["error"]["code"] == "NOT_FOUND"


def test_rotate_invite_invalidates_old_code_and_enables_new_code(aws_tables):
    gid = "9f3a1c2b7d4e8a10"
    old_code = "OLD1234567"
    database.put_item(
        "groups",
        make_group(group_id=gid, owner_sub=ORGANIZER_SUB, invite_code=old_code, status="OPEN"),
    )
    database.put_item("members", make_member(group_id=gid, user_sub=ORGANIZER_SUB))

    resp = lambda_handler(
        make_event("POST /groups/{id}/invite", ORGANIZER_SUB, path_params={"id": gid}),
        None,
    )
    assert resp["statusCode"] == 200
    token = json.loads(resp["body"])["data"]["inviteToken"]
    parsed_gid, new_code = invites.parse_invite_token(token)
    assert parsed_gid == gid
    assert len(new_code) == INVITE_CODE_LENGTH
    assert all(ch in CROCKFORD_BASE32_ALPHABET for ch in new_code)
    assert new_code != old_code

    # Old code is immediately invalid.
    old_join = lambda_handler(
        make_event(
            "POST /groups/{id}/join",
            "user-joiner",
            path_params={"id": gid},
            body={"inviteCode": old_code, "displayName": "Ravi"},
        ),
        None,
    )
    assert old_join["statusCode"] == 404
    assert json.loads(old_join["body"])["error"]["code"] == "INVALID_INVITE"

    # New code succeeds.
    new_join = lambda_handler(
        make_event(
            "POST /groups/{id}/join",
            "user-joiner",
            path_params={"id": gid},
            body={"inviteCode": new_code, "displayName": "Ravi"},
        ),
        None,
    )
    assert new_join["statusCode"] == 200
    assert json.loads(new_join["body"])["data"]["group"]["memberCount"] == 2


@pytest.mark.parametrize("status", ["DRAWN", "REVEALING", "COMPLETED"])
def test_rotate_invite_auth_status_and_body_guards(aws_tables, status):
    gid = "9f3a1c2b7d4e8a10"
    database.put_item("groups", make_group(group_id=gid, owner_sub=ORGANIZER_SUB, status=status))
    database.put_item("members", make_member(group_id=gid, user_sub=ORGANIZER_SUB))
    database.put_item("members", make_member(group_id=gid, user_sub="user-2"))
    database.put_item(
        "members",
        make_member(group_id=gid, user_sub="user-left", memberStatus="WITHDRAWN"),
    )

    state_resp = lambda_handler(
        make_event("POST /groups/{id}/invite", ORGANIZER_SUB, path_params={"id": gid}),
        None,
    )
    assert state_resp["statusCode"] == 409
    assert json.loads(state_resp["body"])["error"]["code"] == "GROUP_NOT_OPEN"

    forbidden_resp = lambda_handler(
        make_event("POST /groups/{id}/invite", "user-2", path_params={"id": gid}),
        None,
    )
    assert forbidden_resp["statusCode"] == 403
    assert json.loads(forbidden_resp["body"])["error"]["code"] == "FORBIDDEN"

    for bad_sub in ("stranger", "user-left"):
        missing_resp = lambda_handler(
            make_event("POST /groups/{id}/invite", bad_sub, path_params={"id": gid}),
            None,
        )
        assert missing_resp["statusCode"] == 404
        assert json.loads(missing_resp["body"])["error"]["code"] == "NOT_FOUND"

    database.update_item(
        "groups",
        {"groupId": gid},
        "SET #status = :open",
        names={"#status": "status"},
        values={":open": "OPEN"},
    )
    bad_body_resp = lambda_handler(
        make_event(
            "POST /groups/{id}/invite",
            ORGANIZER_SUB,
            path_params={"id": gid},
            body={"extra": True},
        ),
        None,
    )
    assert bad_body_resp["statusCode"] == 400
    assert json.loads(bad_body_resp["body"])["error"]["code"] == "VALIDATION_ERROR"
