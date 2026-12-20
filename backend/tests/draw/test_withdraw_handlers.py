"""Unit tests for POST /groups/{id}/withdraw across all 4 branches (P4-07)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from handlers import draw as draw_handler
from handlers import members as members_handler
from handlers import reveal as reveal_handler
from handlers import withdraw as withdraw_handler
from services import assignments_store, database, invites
from services.constants import (
    GROUP_STATUS_COMPLETED,
    GROUP_STATUS_DRAWN,
    GROUP_STATUS_OPEN,
    GROUP_STATUS_REVEALING,
    MEMBER_STATUS_ACTIVE,
    MEMBER_STATUS_WITHDRAWN,
)
from services.context import build_context
from services.errors import ApiError
from tests.conftest import ORGANIZER_SUB, make_event, make_group, make_member

GROUP_ID = "9f3a1c2b7d4e8a10"
INVITE_CODE = "K7M2Q9XW4B"


def _ctx(route_key: str, sub: str, body: dict[str, Any] | None = None):
    return build_context(
        make_event(route_key, sub=sub, path_params={"id": GROUP_ID}, body=body)
    )


def _data(resp: dict[str, Any]) -> dict[str, Any]:
    return json.loads(resp["body"])["data"]


def _seed_members(subs: list[str], exclusions: dict[str, list[str]] | None = None) -> None:
    exclusions = exclusions or {}
    for idx, sub in enumerate(subs):
        make_member(
            group_id=GROUP_ID,
            user_sub=sub,
            display_name=f"Member {idx}",
            exclusions=exclusions.get(sub, []),
            wishlist=[f"gift-{idx}"],
            put_item=True,
        )


def _snapshot_assignments(subs: list[str]) -> dict[str, dict[str, Any] | None]:
    return {sub: assignments_store.get_own(GROUP_ID, sub, consistent=True) for sub in subs}


def test_withdraw_while_open_marks_withdrawn_and_bumps_input_version(aws_tables):
    make_group(
        group_id=GROUP_ID,
        status=GROUP_STATUS_OPEN,
        input_version=2,
        draw_version=0,
        invite_code=INVITE_CODE,
        put_item=True,
    )
    _seed_members([ORGANIZER_SUB, "u1", "u2"])

    resp = withdraw_handler.handle_withdraw(_ctx("POST /groups/{id}/withdraw", "u1"))
    assert resp["statusCode"] == 200
    assert _data(resp) == {
        "outcome": "REMOVED_BEFORE_DRAW",
        "groupStatus": GROUP_STATUS_OPEN,
        "drawVersion": 0,
    }

    member = database.get_member(GROUP_ID, "u1", consistent=True)
    assert member is not None
    assert member["memberStatus"] == MEMBER_STATUS_WITHDRAWN
    group = database.get_group(GROUP_ID, consistent=True)
    assert group is not None
    assert group["inputVersion"] == 3
    assert group["status"] == GROUP_STATUS_OPEN

    # Withdrawn member gets 404 on group endpoints and cannot rejoin (409 ALREADY_MEMBER).
    with pytest.raises(ApiError) as exc_reveal:
        reveal_handler.handle_reveal(_ctx("GET /groups/{id}/reveal", "u1"))
    assert exc_reveal.value.status == 404
    assert exc_reveal.value.code == "NOT_FOUND"

    with pytest.raises(ApiError) as exc_rejoin:
        members_handler.join_group(
            _ctx(
                "POST /groups/{id}/join",
                "u1",
                body={"inviteCode": INVITE_CODE, "displayName": "Back Again"},
            )
        )
    assert exc_rejoin.value.status == 409
    assert exc_rejoin.value.code == "ALREADY_MEMBER"


def test_withdraw_while_drawn_redraws_and_ignores_exclusions_pointing_at_leaver(aws_tables):
    subs = [ORGANIZER_SUB, "u1", "u2", "u3"]
    make_group(group_id=GROUP_ID, status=GROUP_STATUS_OPEN, put_item=True)
    # u1 and u2 exclude u3; when u3 leaves, remaining 3 can still match cleanly.
    _seed_members(subs, exclusions={"u1": ["u3"], "u2": ["u3"]})
    draw_handler.handle_draw(_ctx("POST /groups/{id}/draw", ORGANIZER_SUB))

    resp = withdraw_handler.handle_withdraw(_ctx("POST /groups/{id}/withdraw", "u3"))
    assert resp["statusCode"] == 200
    assert _data(resp) == {
        "outcome": "REDRAWN",
        "groupStatus": GROUP_STATUS_DRAWN,
        "drawVersion": 2,
    }

    assert assignments_store.get_own(GROUP_ID, "u3", consistent=True) is None
    remaining = [ORGANIZER_SUB, "u1", "u2"]
    recipients = set()
    for sub in remaining:
        row = assignments_store.get_own(GROUP_ID, sub, consistent=True)
        assert row is not None
        assert row["drawVersion"] == 2
        assert row["recipientSub"] != sub
        assert row["recipientSub"] in remaining
        recipients.add(row["recipientSub"])
    assert recipients == set(remaining)


def test_withdraw_while_drawn_with_fewer_than_3_remaining_invalidates_draw(aws_tables):
    subs = [ORGANIZER_SUB, "u1", "u2"]
    make_group(group_id=GROUP_ID, status=GROUP_STATUS_OPEN, input_version=1, put_item=True)
    _seed_members(subs)
    draw_handler.handle_draw(_ctx("POST /groups/{id}/draw", ORGANIZER_SUB))

    resp = withdraw_handler.handle_withdraw(_ctx("POST /groups/{id}/withdraw", "u2"))
    assert _data(resp) == {
        "outcome": "DRAW_INVALIDATED",
        "groupStatus": GROUP_STATUS_OPEN,
        "drawVersion": 2,
    }

    group = database.get_group(GROUP_ID, consistent=True)
    assert group["status"] == GROUP_STATUS_OPEN
    assert group["drawVersion"] == 2
    assert group["inputVersion"] == 2
    assert group["integrityReport"] is None
    assert assignments_store.query_all_keys_for_group(GROUP_ID) == []


def test_withdraw_while_drawn_with_impossible_redraw_invalidates_draw(aws_tables):
    # 4 members: u1->u2, u2->u3, u3->u4, u4->u1 initially works.
    # If u1 excludes u2 and u3 excludes u2, u2 must receive from u4 or u1/u3...
    # Better: u1 excludes u3, u2 excludes u3, u4 can give to u3. When u4 leaves,
    # neither u1 nor u2 can give to u3 -> Hall's condition violated for {u1, u2, u3}!
    subs = [ORGANIZER_SUB, "u1", "u2", "u3"]
    make_group(group_id=GROUP_ID, status=GROUP_STATUS_OPEN, put_item=True)
    _seed_members(
        subs,
        exclusions={
            "u1": ["u2"],
            "u2": ["u1"],
            # With ORGANIZER_SUB present: u1->u3/org, u2->u3/org, u3->u1/u2/org, org->u1/u2/u3 works!
            # Actually let's check: when ORGANIZER_SUB cannot leave, u3 leaves:
            # Remaining: org, u1, u2. u1 excludes u2 -> u1->org; u2 excludes u1 -> u2->org -> impossible!
        },
    )
    draw_handler.handle_draw(_ctx("POST /groups/{id}/draw", ORGANIZER_SUB))

    resp = withdraw_handler.handle_withdraw(_ctx("POST /groups/{id}/withdraw", "u3"))
    assert _data(resp) == {
        "outcome": "DRAW_INVALIDATED",
        "groupStatus": GROUP_STATUS_OPEN,
        "drawVersion": 2,
    }
    assert assignments_store.query_all_keys_for_group(GROUP_ID) == []
    assert database.get_group(GROUP_ID, consistent=True)["integrityReport"] is None


def test_withdraw_while_revealing_freezes_assignments_and_chains_rescue_tasks(aws_tables):
    subs = [ORGANIZER_SUB, "u1", "u2", "u3"]
    make_group(group_id=GROUP_ID, status=GROUP_STATUS_OPEN, put_item=True)
    _seed_members(subs)
    draw_handler.handle_draw(_ctx("POST /groups/{id}/draw", ORGANIZER_SUB))

    # First reveal moves group to REVEALING.
    reveal_handler.handle_reveal(_ctx("GET /groups/{id}/reveal", ORGANIZER_SUB))
    before = _snapshot_assignments(subs)

    # u1 withdraws -> creates rescue task for u1's recipient (if active).
    u1_recipient_sub = before["u1"]["recipientSub"]
    u1_recipient_name = database.get_member(GROUP_ID, u1_recipient_sub)["displayName"]
    resp1 = withdraw_handler.handle_withdraw(_ctx("POST /groups/{id}/withdraw", "u1"))
    assert _data(resp1) == {
        "outcome": "FROZEN_RESCUE_CREATED",
        "groupStatus": GROUP_STATUS_REVEALING,
        "drawVersion": 1,
    }
    assert _snapshot_assignments(subs) == before

    group = database.get_group(GROUP_ID, consistent=True)
    assert len(group["rescueTasks"]) == 1
    task = group["rescueTasks"][0]
    assert task["type"] == "ORPHANED_RECIPIENT"
    assert task["recipientDisplayName"] == u1_recipient_name
    assert task["status"] == "OPEN"
    assert task["resolvedAt"] is None
    assert "u1" not in json.dumps(task)

    # Chain withdrawal: find who gave to u1 (u1 is now WITHDRAWN).
    giver_to_u1 = next(sub for sub, row in before.items() if row["recipientSub"] == "u1")
    if giver_to_u1 != ORGANIZER_SUB:
        withdraw_handler.handle_withdraw(_ctx("POST /groups/{id}/withdraw", giver_to_u1))
        assert _snapshot_assignments(subs) == before
        # Recipient was already WITHDRAWN, so no extra task should be added for u1.
        assert len(database.get_group(GROUP_ID, consistent=True)["rescueTasks"]) == 1


def test_organizer_cannot_withdraw_until_group_is_completed(aws_tables):
    make_group(group_id=GROUP_ID, status=GROUP_STATUS_OPEN, put_item=True)
    _seed_members([ORGANIZER_SUB, "u1", "u2"])

    with pytest.raises(ApiError) as exc_org:
        withdraw_handler.handle_withdraw(_ctx("POST /groups/{id}/withdraw", ORGANIZER_SUB))
    assert exc_org.value.status == 409
    assert exc_org.value.code == "ORGANIZER_CANNOT_WITHDRAW"

    database.update_item(
        "groups",
        {"groupId": GROUP_ID},
        "SET #s = :c",
        names={"#s": "status"},
        values={":c": GROUP_STATUS_COMPLETED},
    )
    result = withdraw_handler.handle_withdraw(_ctx("POST /groups/{id}/withdraw", ORGANIZER_SUB))
    assert json.loads(result["body"])["data"]["outcome"] == "LEFT_COMPLETED"
    assert database.get_member(GROUP_ID, ORGANIZER_SUB)["memberStatus"] == "WITHDRAWN"
