"""P2-08: list_members privacy-safe roster tests against moto."""

from __future__ import annotations

import json
from typing import Any

from app import lambda_handler
from services import database, refs
from tests.conftest import ORGANIZER_SUB, make_event, make_group, make_member

ALLOWED_MEMBER_KEYS = {
    "memberRef",
    "displayName",
    "isOrganizer",
    "isMe",
    "hasWishlist",
    "hasExclusions",
}

FORBIDDEN_KEYS = {
    "sub",
    "userSub",
    "ownerSub",
    "wishlist",
    "exclusions",
    "winterWish",
    "pledgedBySub",
    "kindnessCompleted",
    "memberStatus",
    "joinedAt",
    "GSI1PK",
    "GSI1SK",
    "inviteCodeHash",
    "inputVersion",
    "integrityReport",
    "rescueTasks",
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


def test_list_members_active_only_and_privacy_safe(aws_tables):
    gid = "9f3a1c2b7d4e8a10"
    database.put_item("groups", make_group(group_id=gid, owner_sub=ORGANIZER_SUB, status="DRAWN"))
    database.put_item(
        "members",
        make_member(
            group_id=gid,
            user_sub=ORGANIZER_SUB,
            display_name="Asha",
            wishlist=["secret-book-item"],
            exclusions=[],
            joined_at="2026-12-18T10:00:00Z",
            winter_wish={
                "text": "Warm socks",
                "status": "PLEDGED",
                "createdAt": "2026-12-18T10:05:00Z",
                "pledgedBySub": "secret-pledger-sub",
            },
        ),
    )
    database.put_item(
        "members",
        make_member(
            group_id=gid,
            user_sub="member-ravi-sub",
            display_name="Ravi",
            wishlist=[],
            exclusions=[ORGANIZER_SUB],
            joined_at="2026-12-18T10:01:00Z",
        ),
    )
    database.put_item(
        "members",
        make_member(
            group_id=gid,
            user_sub="member-left-sub",
            display_name="WithdrawnUser",
            memberStatus="WITHDRAWN",
            joined_at="2026-12-18T10:02:00Z",
        ),
    )

    resp = lambda_handler(
        make_event("GET /groups/{id}/members", "member-ravi-sub", path_params={"id": gid}),
        None,
    )
    assert resp["statusCode"] == 200
    raw_body = resp["body"]
    data = json.loads(raw_body)["data"]

    assert not (_all_keys(data) & FORBIDDEN_KEYS)
    assert "secret-book-item" not in raw_body
    assert "secret-pledger-sub" not in raw_body
    assert ORGANIZER_SUB not in raw_body
    assert "member-ravi-sub" not in raw_body
    assert "WithdrawnUser" not in raw_body

    members = data["members"]
    assert len(members) == 2
    assert all(set(item.keys()) == ALLOWED_MEMBER_KEYS for item in members)
    assert members == [
        {
            "memberRef": refs.member_ref(gid, ORGANIZER_SUB),
            "displayName": "Asha",
            "isOrganizer": True,
            "isMe": False,
            "hasWishlist": True,
            "hasExclusions": False,
        },
        {
            "memberRef": refs.member_ref(gid, "member-ravi-sub"),
            "displayName": "Ravi",
            "isOrganizer": False,
            "isMe": True,
            "hasWishlist": False,
            "hasExclusions": True,
        },
    ]


def test_list_members_works_in_completed_and_rejects_non_members(aws_tables):
    gid = "9f3a1c2b7d4e8a10"
    database.put_item("groups", make_group(group_id=gid, owner_sub=ORGANIZER_SUB, status="COMPLETED"))
    database.put_item("members", make_member(group_id=gid, user_sub=ORGANIZER_SUB))
    database.put_item(
        "members",
        make_member(group_id=gid, user_sub="user-left", memberStatus="WITHDRAWN"),
    )

    ok_resp = lambda_handler(
        make_event("GET /groups/{id}/members", ORGANIZER_SUB, path_params={"id": gid}),
        None,
    )
    assert ok_resp["statusCode"] == 200
    assert len(json.loads(ok_resp["body"])["data"]["members"]) == 1

    for bad_sub in ("stranger", "user-left"):
        bad_resp = lambda_handler(
            make_event("GET /groups/{id}/members", bad_sub, path_params={"id": gid}),
            None,
        )
        assert bad_resp["statusCode"] == 404
        assert json.loads(bad_resp["body"])["error"]["code"] == "NOT_FOUND"

    missing_resp = lambda_handler(
        make_event("GET /groups/{id}/members", ORGANIZER_SUB, path_params={"id": "missing-id"}),
        None,
    )
    assert missing_resp["statusCode"] == 404
    assert json.loads(missing_resp["body"])["error"]["code"] == "NOT_FOUND"
