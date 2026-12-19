"""Private reveal and freeze-before-disclose tests (P4-06)."""

from __future__ import annotations

import json

import pytest

from handlers import draw as draw_handler
from handlers import reveal as reveal_handler
from services import assignments_store, database
from services.constants import MEMBER_STATUS_WITHDRAWN
from services.context import build_context
from services.errors import ApiError
from tests.conftest import ORGANIZER_SUB, make_event, make_group, make_member


GROUP_ID = "group-reveal-handler"
PARTICIPANTS = (ORGANIZER_SUB, "user-b", "user-c", "user-d")


def _context(route_key: str, sub: str, group_id: str = GROUP_ID):
    return build_context(make_event(route_key, sub=sub, path_params={"id": group_id}))


def _seed_group(*, status: str = "OPEN", draw_version: int = 0, with_wishes: bool = True) -> None:
    make_group(
        group_id=GROUP_ID,
        status=status,
        draw_version=draw_version,
        budget_min=250,
        budget_max=600,
        put_item=True,
    )
    for index, sub in enumerate(PARTICIPANTS):
        make_member(
            group_id=GROUP_ID,
            user_sub=sub,
            display_name=f"Member {index}",
            wishlist=["tea", "books"] if with_wishes and sub == "user-b" else [],
            winter_wish={"text": "Warm socks", "status": "OPEN"} if sub == "user-b" else None,
            put_item=True,
        )


def _data(response: dict) -> dict:
    assert response["statusCode"] == 200
    return json.loads(response["body"])["data"]


def _draw() -> dict:
    return _data(draw_handler.handle_draw(_context("POST /groups/{id}/draw", ORGANIZER_SUB)))


def test_reveal_open_group_returns_not_drawn_without_state_change(aws_tables):
    _seed_group()

    with pytest.raises(ApiError) as error:
        reveal_handler.handle_reveal(_context("GET /groups/{id}/reveal", ORGANIZER_SUB))

    assert (error.value.status, error.value.code) == (409, "NOT_DRAWN")
    assert database.get_group(GROUP_ID, consistent=True)["status"] == "OPEN"
    assert assignments_store.query_all_keys_for_group(GROUP_ID) == []


def test_reveal_freezes_before_returning_only_the_callers_match(aws_tables, monkeypatch):
    _seed_group()
    _draw()
    own = assignments_store.get_own(GROUP_ID, ORGANIZER_SUB, consistent=True)
    expected_recipient = database.get_member(GROUP_ID, own["recipientSub"], consistent=True)
    reveal_context = _context("GET /groups/{id}/reveal", ORGANIZER_SUB)

    result = _data(reveal_handler.handle_reveal(reveal_context))

    assert database.get_group(GROUP_ID, consistent=True)["status"] == "REVEALING"
    assert result == {
        "drawVersion": own["drawVersion"],
        "recipientWithdrawn": False,
        "recipient": {
            "displayName": expected_recipient["displayName"],
            "wishlist": expected_recipient["wishlist"],
            "winterWishText": (expected_recipient.get("winterWish") or {}).get("text"),
        },
        "budgetMin": 250,
        "budgetMax": 600,
    }
    assert "recipientSub" not in json.dumps(result)
    assert "giverSub" not in json.dumps(result)

    frozen_group = database.get_group(GROUP_ID, consistent=True)
    frozen_started_at = frozen_group["revealStartedAt"]
    original_now = database.now_iso
    monkeypatch.setattr(database, "now_iso", lambda: pytest.fail("idempotent reveal rewrote the freeze"))
    repeated = _data(reveal_handler.handle_reveal(reveal_context))
    monkeypatch.setattr(database, "now_iso", original_now)

    assert repeated == result
    assert database.get_group(GROUP_ID, consistent=True)["revealStartedAt"] == frozen_started_at


def test_reveal_reports_withdrawn_recipient_without_their_private_preferences(aws_tables):
    _seed_group()
    _draw()
    own = assignments_store.get_own(GROUP_ID, ORGANIZER_SUB, consistent=True)
    database.update_item(
        "members",
        {"groupId": GROUP_ID, "userSub": own["recipientSub"]},
        "SET memberStatus = :withdrawn",
        values={":withdrawn": MEMBER_STATUS_WITHDRAWN},
    )

    result = _data(
        reveal_handler.handle_reveal(_context("GET /groups/{id}/reveal", ORGANIZER_SUB))
    )

    assert result["recipientWithdrawn"] is True
    assert result["recipient"]["wishlist"] == []
    assert result["recipient"]["winterWishText"] is None


def test_reveal_missing_own_assignment_returns_404_and_does_not_freeze(aws_tables):
    _seed_group(status="DRAWN", draw_version=1)

    with pytest.raises(ApiError) as error:
        reveal_handler.handle_reveal(_context("GET /groups/{id}/reveal", ORGANIZER_SUB))

    assert (error.value.status, error.value.code) == (404, "NOT_FOUND")
    assert database.get_group(GROUP_ID, consistent=True)["status"] == "DRAWN"


def test_reveal_retries_with_the_new_assignment_when_a_redraw_wins(aws_tables, monkeypatch):
    _seed_group()
    _draw()
    original_update = database.update_item
    changed = False

    def redraw_before_freeze(table, key, update, **kwargs):
        nonlocal changed
        if table == "groups" and not changed:
            changed = True
            members = database.list_members(GROUP_ID, consistent=True)
            participants = [member["userSub"] for member in members if member["memberStatus"] == "ACTIVE"]
            exclusions = {member["userSub"]: member.get("exclusions", []) for member in members}
            new_assignments, new_report = draw_handler.draw_service.compute_and_validate_draw(
                participants,
                exclusions,
                draw_version=2,
                generated_at=database.now_iso(),
            )
            actions = [
                assignments_store.build_put_item(GROUP_ID, giver, recipient, 2, database.now_iso())
                for giver, recipient in new_assignments.items()
            ]
            actions.append(
                {
                    "op": "update",
                    "table": "groups",
                    "key": {"groupId": GROUP_ID},
                    "update": "SET drawVersion = :new_version, integrityReport = :report",
                    "condition": "#status = :drawn AND drawVersion = :old_version",
                    "names": {"#status": "status"},
                    "values": {":new_version": 2, ":report": new_report, ":drawn": "DRAWN", ":old_version": 1},
                }
            )
            database.transact_write(actions)
            raise database.ConditionalCheckFailed("redraw changed the draw version")
        return original_update(table, key, update, **kwargs)

    monkeypatch.setattr(database, "update_item", redraw_before_freeze)
    result = _data(
        reveal_handler.handle_reveal(_context("GET /groups/{id}/reveal", ORGANIZER_SUB))
    )

    assert changed
    assert result["drawVersion"] == 2
    assert database.get_group(GROUP_ID, consistent=True)["status"] == "REVEALING"
    assert assignments_store.get_own(GROUP_ID, ORGANIZER_SUB, consistent=True)["drawVersion"] == 2


def test_reveal_is_private_to_an_active_group_member(aws_tables):
    _seed_group(status="DRAWN", draw_version=1)
    own_assignment = assignments_store.build_put_item(
        GROUP_ID, "user-b", "user-c", 1, database.now_iso()
    )
    database.transact_write([own_assignment])

    result = _data(
        reveal_handler.handle_reveal(_context("GET /groups/{id}/reveal", "user-b"))
    )
    assert result["recipient"]["displayName"] == "Member 2"

    with pytest.raises(ApiError) as error:
        reveal_handler.handle_reveal(_context("GET /groups/{id}/reveal", "outsider"))
    assert (error.value.status, error.value.code) == (404, "NOT_FOUND")
