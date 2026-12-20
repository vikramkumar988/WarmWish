"""P2-06: create_group, list_groups, get_group, and get_me tests against moto."""

from __future__ import annotations

import json
from typing import Any

import pytest

from app import lambda_handler
from services import database, invites, refs
from services.constants import CROCKFORD_BASE32_ALPHABET, INVITE_CODE_LENGTH
from tests.conftest import ORGANIZER_SUB, make_event, make_group, make_member

FORBIDDEN_KEYS = {
    "ownerSub",
    "inviteCodeHash",
    "inputVersion",
    "integrityReport",
    "rescueTasks",
    "userSub",
    "pledgedBySub",
    "sub",
}


def _all_keys(obj: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(obj, dict):
        for key, value in obj.items():
            found.add(key)
            found.update(_all_keys(value))
    elif isinstance(obj, list):
        for item in obj:
            found.update(_all_keys(item))
    return found


def test_create_group_happy_path_and_atomic_items(aws_tables):
    event = make_event(
        "POST /groups",
        ORGANIZER_SUB,
        body={
            "groupName": "  Hostel\x00 Secret Santa  ",
            "budgetMin": 300,
            "budgetMax": 500,
            "displayName": " Asha ",
        },
    )
    resp = lambda_handler(event, None)
    assert resp["statusCode"] == 201
    payload = json.loads(resp["body"])["data"]

    group = payload["group"]
    token = payload["inviteToken"]
    gid, code = invites.parse_invite_token(token)
    assert gid == group["groupId"]
    assert len(code) == INVITE_CODE_LENGTH
    assert all(ch in CROCKFORD_BASE32_ALPHABET for ch in code)

    assert group["groupName"] == "Hostel Secret Santa"
    assert group["budgetMin"] == 300
    assert group["budgetMax"] == 500
    assert group["status"] == "OPEN"
    assert group["drawVersion"] == 0
    assert group["revealStartedAt"] is None
    assert group["isOrganizer"] is True
    assert group["memberCount"] == 1
    assert group["openRescueTasks"] == 0
    assert not (_all_keys(payload) & FORBIDDEN_KEYS)

    stored_group = database.get_group(gid)
    stored_member = database.get_member(gid, ORGANIZER_SUB)
    assert stored_group is not None
    assert stored_group["ownerSub"] == ORGANIZER_SUB
    assert stored_group["inputVersion"] == 0
    assert invites.verify_invite_code(gid, code, stored_group["inviteCodeHash"]) is True
    assert stored_member is not None
    assert stored_member["displayName"] == "Asha"
    assert stored_member["memberStatus"] == "ACTIVE"
    assert stored_member["GSI1PK"] == f"USER#{ORGANIZER_SUB}"
    assert stored_member["GSI1SK"] == f"GROUP#{gid}"


@pytest.mark.parametrize(
    "body",
    [
        {"groupName": "ab", "budgetMin": 0, "budgetMax": 100, "displayName": "Asha"},
        {"groupName": "x" * 61, "budgetMin": 0, "budgetMax": 100, "displayName": "Asha"},
        {"groupName": "Winter", "budgetMin": -1, "budgetMax": 100, "displayName": "Asha"},
        {"groupName": "Winter", "budgetMin": 500, "budgetMax": 300, "displayName": "Asha"},
        {"groupName": "Winter", "budgetMin": 0, "budgetMax": 100001, "displayName": "Asha"},
        {"groupName": "Winter", "budgetMin": True, "budgetMax": 100, "displayName": "Asha"},
        {"groupName": "Winter", "budgetMin": 0, "budgetMax": 100, "displayName": "   "},
        {
            "groupName": "Winter",
            "budgetMin": 0,
            "budgetMax": 100,
            "displayName": "Asha",
            "sub": "forged",
        },
    ],
)
def test_create_group_validation_errors(aws_tables, body):
    resp = lambda_handler(make_event("POST /groups", ORGANIZER_SUB, body=body), None)
    assert resp["statusCode"] == 400
    assert json.loads(resp["body"])["error"]["code"] == "VALIDATION_ERROR"


def test_list_groups_returns_only_active_memberships(aws_tables):
    database.put_item(
        "groups",
        make_group(group_id="g1", owner_sub="user-a", group_name="Group One", created_at="2026-12-18T10:00:00Z"),
    )
    database.put_item(
        "groups",
        make_group(
            group_id="g2",
            owner_sub="user-other",
            group_name="Group Two",
            status="DRAWN",
            created_at="2026-12-18T11:00:00Z",
        ),
    )
    database.put_item(
        "groups",
        make_group(group_id="g3", owner_sub="user-other", group_name="Withdrawn Group"),
    )
    database.put_item(
        "groups",
        make_group(group_id="g4", owner_sub="user-other", group_name="Unjoined Group"),
    )

    database.put_item("members", make_member(group_id="g1", user_sub="user-a"))
    database.put_item("members", make_member(group_id="g2", user_sub="user-a"))
    database.put_item(
        "members",
        make_member(group_id="g3", user_sub="user-a", memberStatus="WITHDRAWN"),
    )

    resp = lambda_handler(make_event("GET /groups", "user-a"), None)
    assert resp["statusCode"] == 200
    data = json.loads(resp["body"])["data"]
    assert not (_all_keys(data) & FORBIDDEN_KEYS)
    assert data["groups"] == [
        {"groupId": "g2", "groupName": "Group Two", "status": "DRAWN", "isOrganizer": False},
        {"groupId": "g1", "groupName": "Group One", "status": "OPEN", "isOrganizer": True},
    ]

    empty_resp = lambda_handler(make_event("GET /groups", "user-no-groups"), None)
    assert empty_resp["statusCode"] == 200
    assert json.loads(empty_resp["body"])["data"] == {"groups": []}


def test_get_group_organizer_vs_member_and_404_guards(aws_tables):
    gid = "9f3a1c2b7d4e8a10"
    database.put_item(
        "groups",
        make_group(
            group_id=gid,
            owner_sub=ORGANIZER_SUB,
            status="REVEALING",
            draw_version=1,
            reveal_started_at="2026-12-18T11:30:00Z",
            rescue_tasks=[
                {"taskId": "t_1", "status": "OPEN"},
                {"taskId": "t_2", "status": "RESOLVED"},
                {"taskId": "t_3", "status": "OPEN"},
            ],
        ),
    )
    database.put_item("members", make_member(group_id=gid, user_sub=ORGANIZER_SUB))
    database.put_item("members", make_member(group_id=gid, user_sub="user-2", display_name="Ravi"))
    database.put_item(
        "members",
        make_member(group_id=gid, user_sub="user-left", display_name="Left", memberStatus="WITHDRAWN"),
    )

    org_resp = lambda_handler(
        make_event("GET /groups/{id}", ORGANIZER_SUB, path_params={"id": gid}), None
    )
    assert org_resp["statusCode"] == 200
    org_data = json.loads(org_resp["body"])["data"]
    assert org_data["isOrganizer"] is True
    assert org_data["memberCount"] == 2
    assert org_data["openRescueTasks"] == 2
    assert org_data["status"] == "REVEALING"
    assert not (_all_keys(org_data) & FORBIDDEN_KEYS)

    mem_resp = lambda_handler(
        make_event("GET /groups/{id}", "user-2", path_params={"id": gid}), None
    )
    assert mem_resp["statusCode"] == 200
    mem_data = json.loads(mem_resp["body"])["data"]
    assert mem_data["isOrganizer"] is False
    assert mem_data["memberCount"] == 2
    assert "openRescueTasks" not in mem_data
    assert not (_all_keys(mem_data) & FORBIDDEN_KEYS)

    for bad_sub in ("stranger", "user-left"):
        bad_resp = lambda_handler(
            make_event("GET /groups/{id}", bad_sub, path_params={"id": gid}), None
        )
        assert bad_resp["statusCode"] == 404
        assert json.loads(bad_resp["body"])["error"]["code"] == "NOT_FOUND"

    missing_resp = lambda_handler(
        make_event("GET /groups/{id}", ORGANIZER_SUB, path_params={"id": "missing-id"}), None
    )
    assert missing_resp["statusCode"] == 404
    assert json.loads(missing_resp["body"])["error"]["code"] == "NOT_FOUND"


def test_get_me_returns_refs_and_hides_pledger_and_subs(aws_tables):
    gid = "9f3a1c2b7d4e8a10"
    database.put_item("groups", make_group(group_id=gid, owner_sub=ORGANIZER_SUB, status="COMPLETED"))
    database.put_item(
        "members",
        make_member(
            group_id=gid,
            user_sub="user-2",
            display_name="Ravi",
            wishlist=["books", "hoodie"],
            exclusions=["secret-excluded-sub-1", "secret-excluded-sub-2"],
            winter_wish={
                "text": "Warm socks",
                "status": "PLEDGED",
                "createdAt": "2026-12-18T10:20:00Z",
                "pledgedBySub": "secret-pledger-sub",
            },
        ),
    )
    database.put_item(
        "members",
        make_member(group_id=gid, user_sub="user-left", memberStatus="WITHDRAWN"),
    )

    resp = lambda_handler(make_event("GET /groups/{id}/me", "user-2", path_params={"id": gid}), None)
    assert resp["statusCode"] == 200
    body_text = resp["body"]
    data = json.loads(body_text)["data"]

    assert data == {
        "memberRef": refs.member_ref(gid, "user-2"),
        "displayName": "Ravi",
        "isOrganizer": False,
        "matchRevealed": False,
        "wishlist": ["books", "hoodie"],
        "exclusions": [
            refs.member_ref(gid, "secret-excluded-sub-1"),
            refs.member_ref(gid, "secret-excluded-sub-2"),
        ],
        "winterWish": {
            "text": "Warm socks",
            "status": "PLEDGED",
            "createdAt": "2026-12-18T10:20:00Z",
        },
    }
    assert not (_all_keys(data) & FORBIDDEN_KEYS)
    assert "secret-pledger-sub" not in body_text
    assert "secret-excluded-sub-1" not in body_text
    assert "user-2" not in body_text

    database.put_item(
        "members",
        make_member(group_id=gid, user_sub=ORGANIZER_SUB, display_name="Asha", winter_wish=None),
    )
    org_resp = lambda_handler(
        make_event("GET /groups/{id}/me", ORGANIZER_SUB, path_params={"id": gid}), None
    )
    assert org_resp["statusCode"] == 200
    org_data = json.loads(org_resp["body"])["data"]
    assert org_data["isOrganizer"] is True
    assert org_data["winterWish"] is None

    for bad_sub in ("stranger", "user-left"):
        bad_resp = lambda_handler(
            make_event("GET /groups/{id}/me", bad_sub, path_params={"id": gid}), None
        )
        assert bad_resp["statusCode"] == 404
        assert json.loads(bad_resp["body"])["error"]["code"] == "NOT_FOUND"
