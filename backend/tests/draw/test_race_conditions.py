"""Atomicity and concurrency race tests for draw, reveal, and withdraw (P4-09)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from handlers import draw as draw_handler
from handlers import reveal as reveal_handler
from handlers import withdraw as withdraw_handler
from services import assignments_store, database, draw_service
from services.constants import (
    GROUP_STATUS_DRAWN,
    GROUP_STATUS_OPEN,
    GROUP_STATUS_REVEALING,
    MEMBER_STATUS_WITHDRAWN,
)
from services.context import build_context
from services.errors import ApiError
from tests.conftest import ORGANIZER_SUB, make_event, make_group, make_member

GROUP_ID = "9f3a1c2b7d4e8a10"


def _ctx(route_key: str, sub: str):
    return build_context(make_event(route_key, sub=sub, path_params={"id": GROUP_ID}))


def _data(resp: dict[str, Any]) -> dict[str, Any]:
    return json.loads(resp["body"])["data"]


def _seed_open_group(subs: list[str]) -> None:
    make_group(group_id=GROUP_ID, status=GROUP_STATUS_OPEN, input_version=1, put_item=True)
    for idx, sub in enumerate(subs):
        make_member(
            group_id=GROUP_ID,
            user_sub=sub,
            display_name=f"Member {idx}",
            put_item=True,
        )


def _inject_before_first_transact_write(monkeypatch, callback) -> None:
    real_transact_write = database.transact_write
    fired = False

    def wrapped(actions):
        nonlocal fired
        if not fired:
            fired = True
            callback()
        return real_transact_write(actions)

    monkeypatch.setattr(database, "transact_write", wrapped)


def _inject_before_first_update_item(monkeypatch, callback) -> None:
    real_update_item = database.update_item
    fired = False

    def wrapped(*args, **kwargs):
        nonlocal fired
        if not fired:
            fired = True
            callback()
        return real_update_item(*args, **kwargs)

    monkeypatch.setattr(database, "update_item", wrapped)


@pytest.mark.parametrize("race_kind", ["join", "exclusions", "withdraw_open"])
def test_open_input_mutation_during_draw_aborts_atomically(aws_tables, monkeypatch, race_kind):
    subs = [ORGANIZER_SUB, "u1", "u2", "u3"]
    _seed_open_group(subs)

    def mutate_inputs():
        if race_kind == "join":
            make_member(group_id=GROUP_ID, user_sub="u4", display_name="Late Joiner", put_item=True)
        elif race_kind == "exclusions":
            database.update_item(
                "members",
                {"groupId": GROUP_ID, "userSub": "u1"},
                "SET exclusions = :ex",
                values={":ex": ["u2"]},
            )
        else:
            database.update_item(
                "members",
                {"groupId": GROUP_ID, "userSub": "u3"},
                "SET memberStatus = :w",
                values={":w": MEMBER_STATUS_WITHDRAWN},
            )
        database.update_item(
            "groups",
            {"groupId": GROUP_ID},
            "SET inputVersion = :iv",
            values={":iv": 2},
        )

    _inject_before_first_transact_write(monkeypatch, mutate_inputs)

    with pytest.raises(ApiError) as exc:
        draw_handler.handle_draw(_ctx("POST /groups/{id}/draw", ORGANIZER_SUB))
    assert exc.value.status == 409
    assert exc.value.code == "DRAW_CONFLICT"
    assert assignments_store.query_all_keys_for_group(GROUP_ID) == []
    assert database.get_group(GROUP_ID, consistent=True)["status"] == GROUP_STATUS_OPEN


def test_two_concurrent_draws_allow_exactly_one_winner(aws_tables, monkeypatch):
    subs = [ORGANIZER_SUB, "u1", "u2"]
    _seed_open_group(subs)

    real_transact_write = database.transact_write
    fired = False

    def racing_second_draw(actions):
        nonlocal fired
        if not fired:
            fired = True
            # Simulate a competing draw committing first.
            assignment, report = draw_service.compute_and_validate_draw(
                subs, {}, draw_version=1, generated_at=database.now_iso()
            )
            draw_service.execute_draw_transaction(
                group_id=GROUP_ID,
                assignment=assignment,
                integrity_report=report,
                expected_input_version=1,
                expected_draw_version=0,
                new_draw_version=1,
                created_at=database.now_iso(),
            )
        return real_transact_write(actions)

    monkeypatch.setattr(database, "transact_write", racing_second_draw)

    with pytest.raises(ApiError) as exc:
        draw_handler.handle_draw(_ctx("POST /groups/{id}/draw", ORGANIZER_SUB))
    assert exc.value.status == 409
    assert exc.value.code == "DRAW_CONFLICT"

    group = database.get_group(GROUP_ID, consistent=True)
    assert group["status"] == GROUP_STATUS_DRAWN
    assert group["drawVersion"] == 1
    assert len(assignments_store.query_all_keys_for_group(GROUP_ID)) == 3


def test_double_reveal_race_recovers_and_returns_caller_recipient(aws_tables, monkeypatch):
    subs = [ORGANIZER_SUB, "u1", "u2"]
    _seed_open_group(subs)
    draw_handler.handle_draw(_ctx("POST /groups/{id}/draw", ORGANIZER_SUB))

    def first_reveal_wins():
        database.update_item(
            "groups",
            {"groupId": GROUP_ID},
            "SET #s = :rev, revealStartedAt = :now",
            condition="#s = :drawn AND drawVersion = :dv",
            names={"#s": "status"},
            values={
                ":rev": GROUP_STATUS_REVEALING,
                ":drawn": GROUP_STATUS_DRAWN,
                ":dv": 1,
                ":now": "2026-12-19T12:00:00Z",
            },
        )

    _inject_before_first_update_item(monkeypatch, first_reveal_wins)

    resp = reveal_handler.handle_reveal(_ctx("GET /groups/{id}/reveal", "u1"))
    assert resp["statusCode"] == 200
    data = _data(resp)
    own = assignments_store.get_own(GROUP_ID, "u1", consistent=True)
    expected_name = database.get_member(GROUP_ID, own["recipientSub"])["displayName"]
    assert data["recipient"]["displayName"] == expected_name
    assert database.get_group(GROUP_ID, consistent=True)["status"] == GROUP_STATUS_REVEALING


def test_reveal_wins_race_against_redraw_and_freezes_assignments(aws_tables, monkeypatch):
    subs = [ORGANIZER_SUB, "u1", "u2", "u3"]
    _seed_open_group(subs)
    draw_handler.handle_draw(_ctx("POST /groups/{id}/draw", ORGANIZER_SUB))
    before = {sub: assignments_store.get_own(GROUP_ID, sub, consistent=True) for sub in subs}

    def reveal_freezes_first():
        reveal_handler.handle_reveal(_ctx("GET /groups/{id}/reveal", ORGANIZER_SUB))

    _inject_before_first_transact_write(monkeypatch, reveal_freezes_first)

    resp = withdraw_handler.handle_withdraw(_ctx("POST /groups/{id}/withdraw", "u1"))
    assert resp["statusCode"] == 200
    assert _data(resp) == {
        "outcome": "FROZEN_RESCUE_CREATED",
        "groupStatus": GROUP_STATUS_REVEALING,
        "drawVersion": 1,
    }
    after = {sub: assignments_store.get_own(GROUP_ID, sub, consistent=True) for sub in subs}
    assert after == before


def test_simultaneous_withdrawals_in_revealing_preserve_both_rescue_tasks(aws_tables, monkeypatch):
    subs = [ORGANIZER_SUB, "u1", "u2", "u3", "u4"]
    _seed_open_group(subs)
    draw_handler.handle_draw(_ctx("POST /groups/{id}/draw", ORGANIZER_SUB))
    reveal_handler.handle_reveal(_ctx("GET /groups/{id}/reveal", ORGANIZER_SUB))

    u1_rec = assignments_store.get_own(GROUP_ID, "u1", consistent=True)["recipientSub"]
    u2_rec = assignments_store.get_own(GROUP_ID, "u2", consistent=True)["recipientSub"]
    # Pick two leavers whose recipients are distinct and neither is the other leaver
    # (if u1->u2 or u2->u1, pick u3/u4 instead so both create active rescue tasks).
    leavers = ["u1", "u2"]
    if u1_rec == "u2" or u2_rec == "u1":
        leavers = ["u1", "u3"]
        if assignments_store.get_own(GROUP_ID, "u1")["recipientSub"] == "u3" or (
            assignments_store.get_own(GROUP_ID, "u3")["recipientSub"] == "u1"
        ):
            leavers = ["u2", "u4"]

    first_leaver, second_leaver = leavers

    def other_withdraws_first():
        withdraw_handler.handle_withdraw(_ctx("POST /groups/{id}/withdraw", first_leaver))

    _inject_before_first_transact_write(monkeypatch, other_withdraws_first)

    resp = withdraw_handler.handle_withdraw(_ctx("POST /groups/{id}/withdraw", second_leaver))
    assert resp["statusCode"] == 200
    assert _data(resp)["outcome"] == "FROZEN_RESCUE_CREATED"

    tasks = database.get_group(GROUP_ID, consistent=True)["rescueTasks"]
    assert len(tasks) == 2
    expected_names = {
        database.get_member(GROUP_ID, assignments_store.get_own(GROUP_ID, leaver)["recipientSub"])[
            "displayName"
        ]
        for leaver in (first_leaver, second_leaver)
    }
    assert {task["recipientDisplayName"] for task in tasks} == expected_names
