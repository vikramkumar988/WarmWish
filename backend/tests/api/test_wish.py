"""P2-11: Winter Warmth wish, pledge/unpledge, and get_wishes tests against moto."""

from __future__ import annotations

import json
from typing import Any

import pytest

from app import lambda_handler
from services import database, refs
from tests.conftest import ORGANIZER_SUB, make_event, make_group, make_member

FORBIDDEN_KEYS = {"pledgedBySub", "userSub", "ownerSub", "sub"}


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


@pytest.mark.parametrize("status", ["OPEN", "DRAWN", "REVEALING"])
def test_put_wish_set_update_and_clear_own_wish(aws_tables, status):
    gid = "9f3a1c2b7d4e8a10"
    database.put_item("groups", make_group(group_id=gid, owner_sub=ORGANIZER_SUB, status=status))
    database.put_item("members", make_member(group_id=gid, user_sub="user-2"))

    set_resp = lambda_handler(
        make_event(
            "PUT /groups/{id}/wish",
            "user-2",
            path_params={"id": gid},
            body={"text": "  Warm\x00 wool socks  "},
        ),
        None,
    )
    assert set_resp["statusCode"] == 200
    wish = json.loads(set_resp["body"])["data"]["winterWish"]
    assert wish["text"] == "Warm wool socks"
    assert wish["status"] == "OPEN"
    assert wish["createdAt"].endswith("Z")

    clear_resp = lambda_handler(
        make_event(
            "PUT /groups/{id}/wish",
            "user-2",
            path_params={"id": gid},
            body={"text": None},
        ),
        None,
    )
    assert clear_resp["statusCode"] == 200
    assert json.loads(clear_resp["body"])["data"] == {"winterWish": None}
    assert database.get_member(gid, "user-2")["winterWish"] is None


def test_put_wish_cannot_edit_or_clear_when_pledged(aws_tables):
    gid = "9f3a1c2b7d4e8a10"
    database.put_item("groups", make_group(group_id=gid, owner_sub=ORGANIZER_SUB, status="OPEN"))
    database.put_item(
        "members",
        make_member(
            group_id=gid,
            user_sub="user-2",
            winter_wish={
                "text": "Warm socks",
                "status": "PLEDGED",
                "createdAt": "2026-12-18T10:00:00Z",
                "pledgedBySub": "user-3",
            },
        ),
    )

    for payload in ({"text": "New wish"}, {"text": None}):
        resp = lambda_handler(
            make_event("PUT /groups/{id}/wish", "user-2", path_params={"id": gid}, body=payload),
            None,
        )
        assert resp["statusCode"] == 409
        assert json.loads(resp["body"])["error"]["code"] == "WISH_ALREADY_PLEDGED"


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"text": ""},
        {"text": "   "},
        {"text": "x" * 141},
        {"memberRef": "abc"},
        {"pledge": True},
        {"text": "Warm socks", "memberRef": "abc", "pledge": True},
        {"text": "Warm socks", "sub": "forged"},
        {"memberRef": "abc", "pledge": "yes"},
    ],
)
def test_put_wish_validation_errors(aws_tables, body):
    gid = "9f3a1c2b7d4e8a10"
    database.put_item("groups", make_group(group_id=gid, owner_sub=ORGANIZER_SUB, status="OPEN"))
    database.put_item("members", make_member(group_id=gid, user_sub="user-2"))

    resp = lambda_handler(
        make_event("PUT /groups/{id}/wish", "user-2", path_params={"id": gid}, body=body),
        None,
    )
    assert resp["statusCode"] == 400
    assert json.loads(resp["body"])["error"]["code"] == "VALIDATION_ERROR"


def test_pledge_race_unpledge_and_leak_protection(aws_tables):
    gid = "9f3a1c2b7d4e8a10"
    database.put_item("groups", make_group(group_id=gid, owner_sub=ORGANIZER_SUB, status="DRAWN"))
    database.put_item(
        "members",
        make_member(
            group_id=gid,
            user_sub="user-owner",
            display_name="Asha",
            winter_wish={"text": "Hot chocolate", "status": "OPEN", "createdAt": "2026-12-18T10:00:00Z"},
        ),
    )
    database.put_item("members", make_member(group_id=gid, user_sub="user-pledger-1", display_name="Ravi"))
    database.put_item("members", make_member(group_id=gid, user_sub="user-pledger-2", display_name="Meera"))
    database.put_item("members", make_member(group_id=gid, user_sub="user-no-wish", display_name="NoWish"))
    database.put_item(
        "members",
        make_member(
            group_id=gid,
            user_sub="user-left",
            display_name="Left",
            memberStatus="WITHDRAWN",
            winter_wish={"text": "Hidden", "status": "OPEN", "createdAt": "2026-12-18T10:00:00Z"},
        ),
    )

    owner_ref = refs.member_ref(gid, "user-owner")

    # Cannot pledge own wish.
    own_resp = lambda_handler(
        make_event(
            "PUT /groups/{id}/wish",
            "user-owner",
            path_params={"id": gid},
            body={"memberRef": owner_ref, "pledge": True},
        ),
        None,
    )
    assert own_resp["statusCode"] == 400
    assert json.loads(own_resp["body"])["error"]["code"] == "CANNOT_PLEDGE_OWN_WISH"

    # First pledge succeeds without leaking pledgedBySub.
    p1_resp = lambda_handler(
        make_event(
            "PUT /groups/{id}/wish",
            "user-pledger-1",
            path_params={"id": gid},
            body={"memberRef": owner_ref, "pledge": True},
        ),
        None,
    )
    assert p1_resp["statusCode"] == 200
    assert json.loads(p1_resp["body"])["data"] == {
        "memberRef": owner_ref,
        "status": "PLEDGED",
        "pledgedByMe": True,
    }
    assert not (_all_keys(json.loads(p1_resp["body"])) & FORBIDDEN_KEYS)
    assert "user-pledger-1" not in p1_resp["body"]

    # Second pledge fails (pledge race).
    p2_resp = lambda_handler(
        make_event(
            "PUT /groups/{id}/wish",
            "user-pledger-2",
            path_params={"id": gid},
            body={"memberRef": owner_ref, "pledge": True},
        ),
        None,
    )
    assert p2_resp["statusCode"] == 409
    assert json.loads(p2_resp["body"])["error"]["code"] == "WISH_ALREADY_PLEDGED"

    # Unpledge by non-pledger fails.
    bad_unpledge = lambda_handler(
        make_event(
            "PUT /groups/{id}/wish",
            "user-pledger-2",
            path_params={"id": gid},
            body={"memberRef": owner_ref, "pledge": False},
        ),
        None,
    )
    assert bad_unpledge["statusCode"] == 409
    assert json.loads(bad_unpledge["body"])["error"]["code"] == "PLEDGE_NOT_YOURS"

    # Unpledge by original pledger succeeds and clears pledgedBySub in DynamoDB.
    good_unpledge = lambda_handler(
        make_event(
            "PUT /groups/{id}/wish",
            "user-pledger-1",
            path_params={"id": gid},
            body={"memberRef": owner_ref, "pledge": False},
        ),
        None,
    )
    assert good_unpledge["statusCode"] == 200
    assert json.loads(good_unpledge["body"])["data"] == {
        "memberRef": owner_ref,
        "status": "OPEN",
        "pledgedByMe": False,
    }
    stored_wish = database.get_member(gid, "user-owner")["winterWish"]
    assert stored_wish["status"] == "OPEN"
    assert "pledgedBySub" not in stored_wish

    # Unknown, no-wish, and withdrawn targets return 404 NOT_FOUND.
    for target_ref in (
        "unknown-ref-000000",
        refs.member_ref(gid, "user-no-wish"),
        refs.member_ref(gid, "user-left"),
    ):
        nf_resp = lambda_handler(
            make_event(
                "PUT /groups/{id}/wish",
                "user-pledger-1",
                path_params={"id": gid},
                body={"memberRef": target_ref, "pledge": True},
            ),
            None,
        )
        assert nf_resp["statusCode"] == 404
        assert json.loads(nf_resp["body"])["error"]["code"] == "NOT_FOUND"


def test_get_wishes_excludes_self_and_withdrawn_and_hides_pledger_sub(aws_tables):
    gid = "9f3a1c2b7d4e8a10"
    database.put_item("groups", make_group(group_id=gid, owner_sub=ORGANIZER_SUB, status="COMPLETED"))
    database.put_item(
        "members",
        make_member(
            group_id=gid,
            user_sub="user-caller",
            display_name="Caller",
            winter_wish={"text": "Caller wish", "status": "OPEN", "createdAt": "2026-12-18T09:00:00Z"},
        ),
    )
    database.put_item(
        "members",
        make_member(
            group_id=gid,
            user_sub="user-a",
            display_name="Asha",
            winter_wish={
                "text": "Warm blanket",
                "status": "PLEDGED",
                "createdAt": "2026-12-18T10:00:00Z",
                "pledgedBySub": "user-caller",
            },
        ),
    )
    database.put_item(
        "members",
        make_member(
            group_id=gid,
            user_sub="user-b",
            display_name="Ravi",
            winter_wish={
                "text": "Tea mug",
                "status": "PLEDGED",
                "createdAt": "2026-12-18T11:00:00Z",
                "pledgedBySub": "secret-other-pledger",
            },
        ),
    )
    database.put_item(
        "members",
        make_member(group_id=gid, user_sub="user-c", display_name="NoWish", winter_wish=None),
    )
    database.put_item(
        "members",
        make_member(
            group_id=gid,
            user_sub="user-left",
            display_name="Withdrawn",
            memberStatus="WITHDRAWN",
            winter_wish={"text": "Gone", "status": "OPEN", "createdAt": "2026-12-18T12:00:00Z"},
        ),
    )

    resp = lambda_handler(
        make_event("GET /groups/{id}/wishes", "user-caller", path_params={"id": gid}),
        None,
    )
    assert resp["statusCode"] == 200
    body_text = resp["body"]
    data = json.loads(body_text)["data"]
    assert not (_all_keys(data) & FORBIDDEN_KEYS)
    assert "secret-other-pledger" not in body_text
    assert "user-caller" not in body_text
    assert "user-a" not in body_text
    assert "user-b" not in body_text
    assert "Caller wish" not in body_text
    assert "Withdrawn" not in body_text

    assert data["wishes"] == [
        {
            "memberRef": refs.member_ref(gid, "user-a"),
            "displayName": "Asha",
            "text": "Warm blanket",
            "status": "PLEDGED",
            "pledgedByMe": True,
        },
        {
            "memberRef": refs.member_ref(gid, "user-b"),
            "displayName": "Ravi",
            "text": "Tea mug",
            "status": "PLEDGED",
            "pledgedByMe": False,
        },
    ]

    # Completed rejects write but allows read; non-member/withdrawn get 404.
    write_completed = lambda_handler(
        make_event("PUT /groups/{id}/wish", "user-caller", path_params={"id": gid}, body={"text": "New"}),
        None,
    )
    assert write_completed["statusCode"] == 409
    assert json.loads(write_completed["body"])["error"]["code"] == "INVALID_GROUP_STATE"

    for bad_sub in ("stranger", "user-left"):
        bad_resp = lambda_handler(
            make_event("GET /groups/{id}/wishes", bad_sub, path_params={"id": gid}),
            None,
        )
        assert bad_resp["statusCode"] == 404
        assert json.loads(bad_resp["body"])["error"]["code"] == "NOT_FOUND"
