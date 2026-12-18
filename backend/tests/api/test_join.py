"""P2-07: join_group tests against moto and concurrent-race simulations."""

from __future__ import annotations

import json
from typing import Any

import pytest

from app import lambda_handler
from services import database, invites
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


def test_join_group_happy_path_updates_member_and_input_version(aws_tables):
    gid = "9f3a1c2b7d4e8a10"
    code = "K7M2Q9XW4B"
    database.put_item("groups", make_group(group_id=gid, invite_code=code, input_version=2))
    database.put_item("members", make_member(group_id=gid, user_sub=ORGANIZER_SUB))

    resp = lambda_handler(
        make_event(
            "POST /groups/{id}/join",
            "user-new",
            path_params={"id": gid},
            body={"inviteCode": code, "displayName": "  Ravi\x00  "},
        ),
        None,
    )
    assert resp["statusCode"] == 200
    data = json.loads(resp["body"])["data"]
    assert not (_all_keys(data) & FORBIDDEN_KEYS)

    group = data["group"]
    assert group["groupId"] == gid
    assert group["status"] == "OPEN"
    assert group["isOrganizer"] is False
    assert group["memberCount"] == 2
    assert "openRescueTasks" not in group

    member = database.get_member(gid, "user-new")
    assert member is not None
    assert member["displayName"] == "Ravi"
    assert member["memberStatus"] == "ACTIVE"
    assert member["GSI1PK"] == "USER#user-new"
    assert member["GSI1SK"] == f"GROUP#{gid}"

    updated_group = database.get_group(gid)
    assert updated_group is not None
    assert updated_group["inputVersion"] == 3


def test_join_wrong_rotated_and_unknown_group_are_byte_identical(aws_tables, monkeypatch):
    gid = "9f3a1c2b7d4e8a10"
    old_code = "OLD1234567"
    new_code = "NEW1234567"
    database.put_item("groups", make_group(group_id=gid, invite_code=new_code))

    hash_calls: list[str] = []
    real_hash = invites.hash_invite_code

    def spy_hash(group_id: str, invite_code: str) -> str:
        hash_calls.append(group_id)
        return real_hash(group_id, invite_code)

    monkeypatch.setattr(invites, "hash_invite_code", spy_hash)

    wrong_resp = lambda_handler(
        make_event(
            "POST /groups/{id}/join",
            "user-b",
            path_params={"id": gid},
            body={"inviteCode": "WRONGCODE", "displayName": "Bea"},
            request_id="same-req-id",
        ),
        None,
    )
    rotated_resp = lambda_handler(
        make_event(
            "POST /groups/{id}/join",
            "user-b",
            path_params={"id": gid},
            body={"inviteCode": old_code, "displayName": "Bea"},
            request_id="same-req-id",
        ),
        None,
    )
    unknown_resp = lambda_handler(
        make_event(
            "POST /groups/{id}/join",
            "user-b",
            path_params={"id": "unknown-group-id"},
            body={"inviteCode": new_code, "displayName": "Bea"},
            request_id="same-req-id",
        ),
        None,
    )

    assert wrong_resp["statusCode"] == 404
    assert rotated_resp["statusCode"] == 404
    assert unknown_resp["statusCode"] == 404
    assert wrong_resp["body"] == rotated_resp["body"] == unknown_resp["body"]
    assert json.loads(wrong_resp["body"])["error"]["code"] == "INVALID_INVITE"
    # D-46: sha256 work runs for the unknown group just like wrong/rotated codes.
    assert hash_calls == [gid, gid, "unknown-group-id"]


def test_join_duplicate_active_and_withdrawn_return_already_member(aws_tables):
    gid = "9f3a1c2b7d4e8a10"
    code = "K7M2Q9XW4B"
    database.put_item("groups", make_group(group_id=gid, invite_code=code))
    database.put_item("members", make_member(group_id=gid, user_sub="user-active"))
    database.put_item(
        "members",
        make_member(group_id=gid, user_sub="user-withdrawn", memberStatus="WITHDRAWN"),
    )

    for sub in ("user-active", "user-withdrawn"):
        resp = lambda_handler(
            make_event(
                "POST /groups/{id}/join",
                sub,
                path_params={"id": gid},
                body={"inviteCode": code, "displayName": "Again"},
            ),
            None,
        )
        assert resp["statusCode"] == 409
        assert json.loads(resp["body"])["error"]["code"] == "ALREADY_MEMBER"


def test_join_full_group_returns_409_and_ignores_withdrawn_in_cap(aws_tables):
    gid = "9f3a1c2b7d4e8a10"
    code = "K7M2Q9XW4B"
    database.put_item("groups", make_group(group_id=gid, invite_code=code))
    for i in range(39):
        database.put_item(
            "members",
            make_member(group_id=gid, user_sub=f"user-{i}", display_name=f"Member {i}"),
        )
    database.put_item(
        "members",
        make_member(group_id=gid, user_sub="user-left", display_name="Left", memberStatus="WITHDRAWN"),
    )

    # 39 ACTIVE + 1 WITHDRAWN -> 40th ACTIVE member can still join.
    ok_resp = lambda_handler(
        make_event(
            "POST /groups/{id}/join",
            "user-39",
            path_params={"id": gid},
            body={"inviteCode": code, "displayName": "Member 39"},
        ),
        None,
    )
    assert ok_resp["statusCode"] == 200
    assert json.loads(ok_resp["body"])["data"]["group"]["memberCount"] == 40

    # 41st ACTIVE attempt is rejected as GROUP_FULL.
    full_resp = lambda_handler(
        make_event(
            "POST /groups/{id}/join",
            "user-40",
            path_params={"id": gid},
            body={"inviteCode": code, "displayName": "Member 40"},
        ),
        None,
    )
    assert full_resp["statusCode"] == 409
    assert json.loads(full_resp["body"])["error"]["code"] == "GROUP_FULL"


def test_join_after_draw_returns_group_not_open_only_after_valid_code(aws_tables):
    gid = "9f3a1c2b7d4e8a10"
    code = "K7M2Q9XW4B"
    database.put_item("groups", make_group(group_id=gid, invite_code=code, status="DRAWN"))

    wrong_resp = lambda_handler(
        make_event(
            "POST /groups/{id}/join",
            "user-b",
            path_params={"id": gid},
            body={"inviteCode": "WRONGCODE", "displayName": "Bea"},
        ),
        None,
    )
    assert wrong_resp["statusCode"] == 404
    assert json.loads(wrong_resp["body"])["error"]["code"] == "INVALID_INVITE"

    drawn_resp = lambda_handler(
        make_event(
            "POST /groups/{id}/join",
            "user-b",
            path_params={"id": gid},
            body={"inviteCode": code, "displayName": "Bea"},
        ),
        None,
    )
    assert drawn_resp["statusCode"] == 409
    assert json.loads(drawn_resp["body"])["error"]["code"] == "GROUP_NOT_OPEN"


def test_concurrent_join_vs_draw_transaction_rejection(aws_tables, monkeypatch):
    gid = "9f3a1c2b7d4e8a10"
    code = "K7M2Q9XW4B"
    database.put_item("groups", make_group(group_id=gid, invite_code=code, status="OPEN"))

    real_transact = database.transact_write

    def flip_to_drawn_before_commit(actions):
        database.update_item(
            "groups",
            {"groupId": gid},
            "SET #status = :drawn",
            names={"#status": "status"},
            values={":drawn": "DRAWN"},
        )
        return real_transact(actions)

    monkeypatch.setattr(database, "transact_write", flip_to_drawn_before_commit)

    resp = lambda_handler(
        make_event(
            "POST /groups/{id}/join",
            "user-race",
            path_params={"id": gid},
            body={"inviteCode": code, "displayName": "Race"},
        ),
        None,
    )
    assert resp["statusCode"] == 409
    assert json.loads(resp["body"])["error"]["code"] == "GROUP_NOT_OPEN"
    assert database.get_member(gid, "user-race") is None


def test_concurrent_duplicate_join_transaction_rejection(aws_tables, monkeypatch):
    gid = "9f3a1c2b7d4e8a10"
    code = "K7M2Q9XW4B"
    database.put_item("groups", make_group(group_id=gid, invite_code=code, status="OPEN"))

    real_transact = database.transact_write

    def insert_member_before_commit(actions):
        database.put_item("members", make_member(group_id=gid, user_sub="user-race", display_name="First"))
        return real_transact(actions)

    monkeypatch.setattr(database, "transact_write", insert_member_before_commit)

    resp = lambda_handler(
        make_event(
            "POST /groups/{id}/join",
            "user-race",
            path_params={"id": gid},
            body={"inviteCode": code, "displayName": "Second"},
        ),
        None,
    )
    assert resp["statusCode"] == 409
    assert json.loads(resp["body"])["error"]["code"] == "ALREADY_MEMBER"
    assert database.get_group(gid)["inputVersion"] == 0


@pytest.mark.parametrize(
    "body",
    [
        {"inviteCode": "", "displayName": "Bea"},
        {"inviteCode": "K7M2Q9XW4B", "displayName": "   "},
        {"inviteCode": "K7M2Q9XW4B", "displayName": "Bea", "sub": "forged"},
    ],
)
def test_join_validation_errors(aws_tables, body):
    resp = lambda_handler(
        make_event(
            "POST /groups/{id}/join",
            "user-b",
            path_params={"id": "9f3a1c2b7d4e8a10"},
            body=body,
        ),
        None,
    )
    assert resp["statusCode"] == 400
    assert json.loads(resp["body"])["error"]["code"] == "VALIDATION_ERROR"
