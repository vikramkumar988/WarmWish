"""Exchange dates, private progress and recipient confirmation."""

import json

import pytest

from app import lambda_handler
from services import assignments_store
from tests.conftest import ORGANIZER_SUB, make_event, make_group, make_member

GROUP_ID = "gift-progress-test"


def call(route, sub=ORGANIZER_SUB, body=None):
    response = lambda_handler(make_event(route, sub, {"id": GROUP_ID}, body))
    return response["statusCode"], json.loads(response["body"])


def seed():
    make_group(group_id=GROUP_ID, put_item=True)
    for sub in (ORGANIZER_SUB, "user-b", "user-c"):
        make_member(group_id=GROUP_ID, user_sub=sub, display_name=sub, put_item=True)


@pytest.mark.parametrize("value", ["2026-02-30", "20261225", "not-a-date", 123, False])
def test_invalid_exchange_dates(aws_tables, value):
    seed()
    assert call("PUT /groups/{id}/settings", body={"exchangeDate": value})[0] == 400


def test_exchange_date_can_be_set_and_cleared_by_host(aws_tables):
    seed()
    route = "PUT /groups/{id}/settings"
    assert call(route, "user-b", {"exchangeDate": "2026-12-25"})[0] == 403
    assert call(route, body={"exchangeDate": "2026-12-25"})[1]["data"]["group"]["exchangeDate"] == "2026-12-25"
    assert call("GET /groups/{id}")[1]["data"]["exchangeDate"] == "2026-12-25"
    assert "exchangeDate" not in call(route, body={"exchangeDate": None})[1]["data"]["group"]


def test_progress_and_receipt_are_private_and_reveal_scoped(aws_tables):
    seed()
    route = "PUT /groups/{id}/gift-progress"
    assert call(route, body={"status": "PURCHASED"})[0] == 409
    assert call("POST /groups/{id}/draw", body={})[0] == 200
    assert call("GET /groups/{id}/reveal")[0] == 200
    assert call("GET /groups/{id}/me")[1]["data"]["matchRevealed"] is True
    recipient = assignments_store.get_own(GROUP_ID, ORGANIZER_SUB, consistent=True)["recipientSub"]
    assert call(route, "outsider", {"received": True})[0] == 404
    assert call(route, body={"status": "PURCHASED", "userSub": recipient})[0] == 400
    assert call(route, body={"status": "UNKNOWN"})[0] == 400
    assert call(route, body={"received": 1})[0] == 400
    assert call(route, body={"status": "PURCHASED"})[0] == 200
    assert call("GET /groups/{id}/me", recipient)[1]["data"]["incomingGiftProgress"] == "PURCHASED"
    assert call(route, recipient, {"received": True})[0] == 200
    own = call("GET /groups/{id}/me")[1]["data"]
    assert own["giftProgress"] == "PURCHASED" and "giftReceived" not in own
    revealed = call("GET /groups/{id}/reveal")[1]["data"]["recipient"]
    assert revealed["giftReceived"] is True and "giftProgress" not in revealed
    members = call("GET /groups/{id}/members")[1]["data"]
    assert "giftReceived" not in json.dumps(members) and "giftProgress" not in json.dumps(members)
    assert "incomingGiftProgress" not in json.dumps(members)
    assert call(route, recipient, {"received": False})[0] == 200
    assert "giftReceived" not in call("GET /groups/{id}/reveal")[1]["data"]["recipient"]
