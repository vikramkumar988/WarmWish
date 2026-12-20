"""Privacy and validation tests for optional gift delivery preferences."""

import json

import pytest

from app import lambda_handler
from services import assignments_store, database
from tests.conftest import ORGANIZER_SUB, make_event, make_group, make_member

GROUP_ID = "delivery-test-group"


def call(route, sub, body=None):
    response = lambda_handler(make_event(route, sub, {"id": GROUP_ID}, body))
    return response["statusCode"], json.loads(response["body"])


def seed():
    make_group(group_id=GROUP_ID, put_item=True)
    for sub in (ORGANIZER_SUB, "user-b", "user-c"):
        make_member(group_id=GROUP_ID, user_sub=sub, display_name=sub, put_item=True)


@pytest.mark.parametrize("preferences", [[], {}, {"method": []}, {"method": "OTHER"},
                                         {"method": "HOST", "instructions": "x" * 241},
                                         {"method": "HOST", "address": "Private address"},
                                         {"method": "COURIER", "address": "x" * 241},
                                         {"method": "HOST", "recipientSub": "user-b"}])
def test_invalid_preferences_rejected(aws_tables, preferences):
    seed()
    status, _ = call("PUT /groups/{id}/delivery-preferences", ORGANIZER_SUB,
                     {"preferences": preferences})
    assert status == 400


def test_preferences_are_private_to_owner_and_matched_giver(aws_tables):
    seed()
    status, _ = call("POST /groups/{id}/draw", ORGANIZER_SUB, {})
    assert status == 200
    recipient = assignments_store.get_own(GROUP_ID, ORGANIZER_SUB, consistent=True)["recipientSub"]
    preferences = {"method": "HOST", "instructions": "Meet at reception"}
    assert call("PUT /groups/{id}/delivery-preferences", recipient, {"preferences": preferences})[0] == 200
    assert call("PUT /groups/{id}/delivery-preferences", "outsider", {"preferences": preferences})[0] == 404
    assert call("GET /groups/{id}/me", recipient)[1]["data"]["deliveryPreferences"] == preferences
    assert "Meet at reception" not in json.dumps(call("GET /groups/{id}/members", ORGANIZER_SUB)[1])
    assert "Meet at reception" not in json.dumps(call("GET /groups/{id}/me", ORGANIZER_SUB)[1])
    assert call("GET /groups/{id}/reveal", ORGANIZER_SUB)[1]["data"]["recipient"]["deliveryPreferences"] == preferences
    database.update_item("members", {"groupId": GROUP_ID, "userSub": recipient},
                         "SET memberStatus = :status", values={":status": "WITHDRAWN"})
    revealed = call("GET /groups/{id}/reveal", ORGANIZER_SUB)[1]["data"]
    assert revealed["recipientWithdrawn"] is True
    assert "deliveryPreferences" not in revealed["recipient"]


@pytest.mark.parametrize("method", ["MEET", "COURIER"])
def test_address_only_shared_with_matched_sender(aws_tables, method):
    seed()
    assert call("POST /groups/{id}/draw", ORGANIZER_SUB, {})[0] == 200
    recipient = assignments_store.get_own(GROUP_ID, ORGANIZER_SUB, consistent=True)["recipientSub"]
    preferences = {"method": method, "address": "College reception, Pune"}
    assert call("PUT /groups/{id}/delivery-preferences", recipient, {"preferences": preferences})[0] == 200
    assert "College reception" not in json.dumps(call("GET /groups/{id}/members", ORGANIZER_SUB)[1])
    assert call("GET /groups/{id}/reveal", ORGANIZER_SUB)[1]["data"]["recipient"]["deliveryPreferences"]["address"] == preferences["address"]


def test_sharing_can_be_cleared(aws_tables):
    seed()
    route = "PUT /groups/{id}/delivery-preferences"
    assert call(route, ORGANIZER_SUB, {"preferences": {"method": "MEET"}})[0] == 200
    assert call(route, ORGANIZER_SUB, {"preferences": None})[0] == 200
    assert call("GET /groups/{id}/me", ORGANIZER_SUB)[1]["data"]["deliveryPreferences"] is None


def test_organizer_contact_is_opt_in_and_only_visible_to_members(aws_tables):
    seed()
    route = "PUT /groups/{id}/delivery-preferences"
    assert call(route, "user-b", {"organizerContact": "someone@example.com"})[0] == 403
    assert call(route, ORGANIZER_SUB, {"organizerContact": "host@example.com"})[0] == 200
    members = call("GET /groups/{id}/members", "user-b")[1]["data"]["members"]
    assert next(member for member in members if member["isOrganizer"])["organizerContact"] == "host@example.com"
    assert call("GET /groups/{id}/members", "outsider")[0] == 404
    assert call(route, ORGANIZER_SUB, {"organizerContact": None})[0] == 200
    members = call("GET /groups/{id}/members", "user-b")[1]["data"]["members"]
    assert "organizerContact" not in next(member for member in members if member["isOrganizer"])
