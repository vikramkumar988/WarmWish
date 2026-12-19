"""P2-09: put_wishlist and put_exclusions tests against moto."""

from __future__ import annotations

import json

import pytest

from app import lambda_handler
from services import database, refs
from tests.conftest import ORGANIZER_SUB, make_event, make_group, make_member


@pytest.mark.parametrize("status", ["OPEN", "DRAWN", "REVEALING"])
def test_put_wishlist_replaces_trims_and_allows_non_completed(aws_tables, status):
    gid = "9f3a1c2b7d4e8a10"
    database.put_item("groups", make_group(group_id=gid, owner_sub=ORGANIZER_SUB, status=status))
    database.put_item(
        "members",
        make_member(group_id=gid, user_sub="user-2", wishlist=["old item"]),
    )

    resp = lambda_handler(
        make_event(
            "PUT /groups/{id}/wishlist",
            "user-2",
            path_params={"id": gid},
            body={"items": ["  books\x00  ", "chocolate"]},
        ),
        None,
    )
    assert resp["statusCode"] == 200
    assert json.loads(resp["body"])["data"] == {"wishlist": ["books", "chocolate"]}
    assert database.get_member(gid, "user-2")["wishlist"] == ["books", "chocolate"]

    clear_resp = lambda_handler(
        make_event(
            "PUT /groups/{id}/wishlist",
            "user-2",
            path_params={"id": gid},
            body={"items": []},
        ),
        None,
    )
    assert clear_resp["statusCode"] == 200
    assert json.loads(clear_resp["body"])["data"] == {"wishlist": []}
    assert database.get_member(gid, "user-2")["wishlist"] == []


def test_put_wishlist_rejects_completed_and_non_members(aws_tables):
    gid = "9f3a1c2b7d4e8a10"
    database.put_item("groups", make_group(group_id=gid, owner_sub=ORGANIZER_SUB, status="COMPLETED"))
    database.put_item("members", make_member(group_id=gid, user_sub="user-2"))
    database.put_item(
        "members",
        make_member(group_id=gid, user_sub="user-left", memberStatus="WITHDRAWN"),
    )

    completed_resp = lambda_handler(
        make_event(
            "PUT /groups/{id}/wishlist",
            "user-2",
            path_params={"id": gid},
            body={"items": ["books"]},
        ),
        None,
    )
    assert completed_resp["statusCode"] == 409
    assert json.loads(completed_resp["body"])["error"]["code"] == "INVALID_GROUP_STATE"

    for bad_sub in ("stranger", "user-left"):
        resp = lambda_handler(
            make_event(
                "PUT /groups/{id}/wishlist",
                bad_sub,
                path_params={"id": gid},
                body={"items": ["books"]},
            ),
            None,
        )
        assert resp["statusCode"] == 404
        assert json.loads(resp["body"])["error"]["code"] == "NOT_FOUND"


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"items": "books"},
        {"items": [""]},
        {"items": ["   "]},
        {"items": ["x" * 81]},
        {"items": [f"item-{i}" for i in range(21)]},
        {"items": ["books"], "sub": "forged"},
    ],
)
def test_put_wishlist_validation_errors(aws_tables, body):
    gid = "9f3a1c2b7d4e8a10"
    database.put_item("groups", make_group(group_id=gid, owner_sub=ORGANIZER_SUB, status="OPEN"))
    database.put_item("members", make_member(group_id=gid, user_sub="user-2"))

    resp = lambda_handler(
        make_event("PUT /groups/{id}/wishlist", "user-2", path_params={"id": gid}, body=body),
        None,
    )
    assert resp["statusCode"] == 400
    assert json.loads(resp["body"])["error"]["code"] == "VALIDATION_ERROR"


def test_put_exclusions_stores_subs_increments_input_version_and_returns_refs(aws_tables):
    gid = "9f3a1c2b7d4e8a10"
    database.put_item(
        "groups",
        make_group(group_id=gid, owner_sub=ORGANIZER_SUB, status="OPEN", input_version=4),
    )
    database.put_item("members", make_member(group_id=gid, user_sub=ORGANIZER_SUB))
    database.put_item("members", make_member(group_id=gid, user_sub="user-2", display_name="Ravi"))
    database.put_item("members", make_member(group_id=gid, user_sub="user-3", display_name="Meera"))

    ref_org = refs.member_ref(gid, ORGANIZER_SUB)
    ref_3 = refs.member_ref(gid, "user-3")

    resp = lambda_handler(
        make_event(
            "PUT /groups/{id}/exclusions",
            "user-2",
            path_params={"id": gid},
            body={"excludedMemberRefs": [ref_org, ref_3]},
        ),
        None,
    )
    assert resp["statusCode"] == 200
    assert json.loads(resp["body"])["data"] == {"exclusions": [ref_org, ref_3]}
    assert ORGANIZER_SUB not in resp["body"]
    assert "user-3" not in resp["body"]

    stored_member = database.get_member(gid, "user-2")
    assert stored_member["exclusions"] == [ORGANIZER_SUB, "user-3"]
    assert database.get_group(gid)["inputVersion"] == 5

    clear_resp = lambda_handler(
        make_event(
            "PUT /groups/{id}/exclusions",
            "user-2",
            path_params={"id": gid},
            body={"excludedMemberRefs": []},
        ),
        None,
    )
    assert clear_resp["statusCode"] == 200
    assert json.loads(clear_resp["body"])["data"] == {"exclusions": []}
    assert database.get_member(gid, "user-2")["exclusions"] == []
    assert database.get_group(gid)["inputVersion"] == 6


def test_put_exclusions_rejects_invalid_refs_self_duplicates_and_over_limit(aws_tables):
    gid = "9f3a1c2b7d4e8a10"
    database.put_item("groups", make_group(group_id=gid, owner_sub=ORGANIZER_SUB, status="OPEN"))
    database.put_item("members", make_member(group_id=gid, user_sub="user-caller"))
    database.put_item(
        "members",
        make_member(group_id=gid, user_sub="user-withdrawn", memberStatus="WITHDRAWN"),
    )

    extra_refs: list[str] = []
    for i in range(11):
        sub = f"user-other-{i}"
        database.put_item("members", make_member(group_id=gid, user_sub=sub, display_name=f"M{i}"))
        extra_refs.append(refs.member_ref(gid, sub))

    caller_ref = refs.member_ref(gid, "user-caller")
    withdrawn_ref = refs.member_ref(gid, "user-withdrawn")

    bad_bodies = [
        {},
        {"excludedMemberRefs": ["unknown-ref-000000"]},
        {"excludedMemberRefs": [withdrawn_ref]},
        {"excludedMemberRefs": [caller_ref]},
        {"excludedMemberRefs": [extra_refs[0], extra_refs[0]]},
        {"excludedMemberRefs": extra_refs},
        {"excludedMemberRefs": [extra_refs[0]], "sub": "forged"},
    ]
    for body in bad_bodies:
        resp = lambda_handler(
            make_event(
                "PUT /groups/{id}/exclusions",
                "user-caller",
                path_params={"id": gid},
                body=body,
            ),
            None,
        )
        assert resp["statusCode"] == 400
        assert json.loads(resp["body"])["error"]["code"] == "VALIDATION_ERROR"

    assert database.get_group(gid)["inputVersion"] == 0


@pytest.mark.parametrize("status", ["DRAWN", "REVEALING", "COMPLETED"])
def test_put_exclusions_requires_open_status_and_active_member(aws_tables, status):
    gid = "9f3a1c2b7d4e8a10"
    database.put_item("groups", make_group(group_id=gid, owner_sub=ORGANIZER_SUB, status=status))
    database.put_item("members", make_member(group_id=gid, user_sub="user-2"))
    database.put_item(
        "members",
        make_member(group_id=gid, user_sub="user-left", memberStatus="WITHDRAWN"),
    )

    resp = lambda_handler(
        make_event(
            "PUT /groups/{id}/exclusions",
            "user-2",
            path_params={"id": gid},
            body={"excludedMemberRefs": []},
        ),
        None,
    )
    assert resp["statusCode"] == 409
    assert json.loads(resp["body"])["error"]["code"] == "GROUP_NOT_OPEN"

    for bad_sub in ("stranger", "user-left"):
        bad_resp = lambda_handler(
            make_event(
                "PUT /groups/{id}/exclusions",
                bad_sub,
                path_params={"id": gid},
                body={"excludedMemberRefs": []},
            ),
            None,
        )
        assert bad_resp["statusCode"] == 404
        assert json.loads(bad_resp["body"])["error"]["code"] == "NOT_FOUND"


def test_put_exclusions_concurrent_draw_rejection(aws_tables, monkeypatch):
    gid = "9f3a1c2b7d4e8a10"
    database.put_item("groups", make_group(group_id=gid, owner_sub=ORGANIZER_SUB, status="OPEN"))
    database.put_item("members", make_member(group_id=gid, user_sub=ORGANIZER_SUB))
    database.put_item("members", make_member(group_id=gid, user_sub="user-2"))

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
            "PUT /groups/{id}/exclusions",
            "user-2",
            path_params={"id": gid},
            body={"excludedMemberRefs": [refs.member_ref(gid, ORGANIZER_SUB)]},
        ),
        None,
    )
    assert resp["statusCode"] == 409
    assert json.loads(resp["body"])["error"]["code"] == "GROUP_NOT_OPEN"
    assert database.get_member(gid, "user-2")["exclusions"] == []
