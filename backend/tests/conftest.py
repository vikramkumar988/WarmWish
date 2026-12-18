"""Shared moto tables and factories. Part 4 imports `make_event`, `make_group`, and `make_member`."""

import json
import os

import boto3
import pytest

from services.invites import hash_invite_code

GROUP_ID = "9f3a1c2b7d4e8a10"
ORGANIZER_SUB = "user-organizer"
INVITE_CODE = "K7M2Q9XW4B"


def make_group(group_id=GROUP_ID, owner_sub=ORGANIZER_SUB, **overrides) -> dict:
    """Plain Groups item. Override any attribute by name."""
    item = {
        "groupId": group_id,
        "ownerSub": owner_sub,
        "groupName": "Hostel Secret Santa",
        "inviteCodeHash": hash_invite_code(group_id, INVITE_CODE),
        "budgetMin": 300,
        "budgetMax": 500,
        "status": "OPEN",
        "drawVersion": 0,
        "inputVersion": 0,
        "revealStartedAt": None,
        "createdAt": "2026-12-18T10:15:00Z",
        "integrityReport": None,
        "rescueTasks": [],
    }
    item.update(overrides)
    return item


def make_member(group_id=GROUP_ID, user_sub=ORGANIZER_SUB, **overrides) -> dict:
    """Plain Members item. GSI keys follow `userSub` and `groupId` unless overridden."""
    item = {
        "groupId": group_id,
        "userSub": user_sub,
        "displayName": "Asha",
        "wishlist": [],
        "exclusions": [],
        "memberStatus": "ACTIVE",
        "joinedAt": "2026-12-18T10:15:00Z",
        "winterWish": None,
        "kindnessCompleted": [],
    }
    item.update(overrides)
    item.setdefault("GSI1PK", f"USER#{item['userSub']}")
    item.setdefault("GSI1SK", f"GROUP#{item['groupId']}")
    return item


def make_event(route_key, sub, path_params=None, body=None, query=None, headers=None, request_id="req-test-1"):
    """API Gateway HTTP API payload v2 event. `sub` is placed only in the JWT claims."""
    event = {
        "version": "2.0",
        "routeKey": route_key,
        "rawPath": "/",
        "headers": {"content-type": "application/json"},
        "requestContext": {
            "requestId": request_id,
            "http": {"method": route_key.split(" ", 1)[0], "path": "/"},
            "authorizer": {"jwt": {"claims": {}}},
        },
        "isBase64Encoded": False,
    }
    if sub is not None:
        event["requestContext"]["authorizer"]["jwt"]["claims"]["sub"] = sub
    if path_params is not None:
        event["pathParameters"] = path_params
    if query is not None:
        event["queryStringParameters"] = query
    if body is not None:
        event["body"] = body if isinstance(body, str) else json.dumps(body)
    if headers:
        event["headers"].update(headers)
    return event


def _create_tables() -> None:
    dynamodb = boto3.client("dynamodb", region_name="ap-south-1")
    dynamodb.create_table(
        TableName=os.environ["GROUPS_TABLE"],
        BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[{"AttributeName": "groupId", "AttributeType": "S"}],
        KeySchema=[{"AttributeName": "groupId", "KeyType": "HASH"}],
    )
    dynamodb.create_table(
        TableName=os.environ["MEMBERS_TABLE"],
        BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[
            {"AttributeName": "groupId", "AttributeType": "S"},
            {"AttributeName": "userSub", "AttributeType": "S"},
            {"AttributeName": "GSI1PK", "AttributeType": "S"},
            {"AttributeName": "GSI1SK", "AttributeType": "S"},
        ],
        KeySchema=[
            {"AttributeName": "groupId", "KeyType": "HASH"},
            {"AttributeName": "userSub", "KeyType": "RANGE"},
        ],
        GlobalSecondaryIndexes=[
            {
                "IndexName": "GSI1",
                "KeySchema": [
                    {"AttributeName": "GSI1PK", "KeyType": "HASH"},
                    {"AttributeName": "GSI1SK", "KeyType": "RANGE"},
                ],
                # groupId and userSub are the table keys, so DynamoDB projects them
                # automatically. INCLUDE adds memberStatus (INTERFACES.md §10).
                "Projection": {"ProjectionType": "INCLUDE", "NonKeyAttributes": ["memberStatus"]},
            }
        ],
    )
    dynamodb.create_table(
        TableName=os.environ["ASSIGNMENTS_TABLE"],
        BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[
            {"AttributeName": "groupId", "AttributeType": "S"},
            {"AttributeName": "giverSub", "AttributeType": "S"},
        ],
        KeySchema=[
            {"AttributeName": "groupId", "KeyType": "HASH"},
            {"AttributeName": "giverSub", "KeyType": "RANGE"},
        ],
    )


@pytest.fixture
def aws_tables(monkeypatch):
    """Moto DynamoDB with the three WarmWish tables and GSI1. Names come from the environment."""
    monkeypatch.setenv("GROUPS_TABLE", "WarmWishGroups-dev")
    monkeypatch.setenv("MEMBERS_TABLE", "WarmWishMembers-dev")
    monkeypatch.setenv("ASSIGNMENTS_TABLE", "WarmWishAssignments-dev")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "ap-south-1")
    monkeypatch.setenv("AWS_REGION", "ap-south-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "testing")
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    from moto import mock_aws

    with mock_aws():
        _create_tables()
        yield
