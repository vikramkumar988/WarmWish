"""Pytest fixtures (moto DynamoDB §10 schema) and test factories for WarmWish."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
from typing import Any

import boto3
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from services import database, invites  # noqa: E402
from services.constants import GROUP_STATUS_OPEN, MEMBER_STATUS_ACTIVE  # noqa: E402

ORGANIZER_SUB = "user-organizer"

try:
    from moto import mock_aws
except ImportError:  # pragma: no cover - moto <5 fallback
    from moto import mock_dynamodb as mock_aws


@pytest.fixture(autouse=True)
def aws_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set isolated Moto credentials offline; preserve the named profile for live E2E."""
    live_e2e = os.environ.get("WARMWISH_E2E_LIVE", "").strip() == "1"
    credential_env = (
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
        "AWS_SECURITY_TOKEN",
        "AWS_SESSION_TOKEN",
    )
    if live_e2e:
        # These test-only values override AWS_PROFILE and cause Cognito to reject the call.
        for name in credential_env:
            monkeypatch.delenv(name, raising=False)
    else:
        for name in credential_env:
            monkeypatch.setenv(name, "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "ap-south-1")
    monkeypatch.setenv("AWS_REGION", "ap-south-1")
    monkeypatch.setenv("STAGE", os.environ.get("STAGE", "dev"))
    monkeypatch.setenv("GROUPS_TABLE", os.environ.get("GROUPS_TABLE", "WarmWishGroups-dev"))
    monkeypatch.setenv("MEMBERS_TABLE", os.environ.get("MEMBERS_TABLE", "WarmWishMembers-dev"))
    monkeypatch.setenv(
        "ASSIGNMENTS_TABLE", os.environ.get("ASSIGNMENTS_TABLE", "WarmWishAssignments-dev")
    )


def create_tables(ddb: Any | None = None) -> dict[str, str]:
    """Create Groups, Members (+ GSI1), and Assignments tables per INTERFACES.md §10."""
    client = ddb or boto3.client("dynamodb", region_name=os.environ.get("AWS_REGION", "ap-south-1"))
    names = database.table_names()

    client.create_table(
        TableName=names["groups"],
        KeySchema=[{"AttributeName": "groupId", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "groupId", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )

    client.create_table(
        TableName=names["members"],
        KeySchema=[
            {"AttributeName": "groupId", "KeyType": "HASH"},
            {"AttributeName": "userSub", "KeyType": "RANGE"},
        ],
        AttributeDefinitions=[
            {"AttributeName": "groupId", "AttributeType": "S"},
            {"AttributeName": "userSub", "AttributeType": "S"},
            {"AttributeName": "GSI1PK", "AttributeType": "S"},
            {"AttributeName": "GSI1SK", "AttributeType": "S"},
        ],
        GlobalSecondaryIndexes=[
            {
                "IndexName": "GSI1",
                "KeySchema": [
                    {"AttributeName": "GSI1PK", "KeyType": "HASH"},
                    {"AttributeName": "GSI1SK", "KeyType": "RANGE"},
                ],
                "Projection": {
                    "ProjectionType": "INCLUDE",
                    # Base-table key attributes are projected automatically.
                    "NonKeyAttributes": ["memberStatus"],
                },
            }
        ],
        BillingMode="PAY_PER_REQUEST",
    )

    client.create_table(
        TableName=names["assignments"],
        KeySchema=[
            {"AttributeName": "groupId", "KeyType": "HASH"},
            {"AttributeName": "giverSub", "KeyType": "RANGE"},
        ],
        AttributeDefinitions=[
            {"AttributeName": "groupId", "AttributeType": "S"},
            {"AttributeName": "giverSub", "AttributeType": "S"},
        ],
        BillingMode="PAY_PER_REQUEST",
    )

    return names


@pytest.fixture
def dynamodb_tables(aws_env: None):
    """Spin up moto DynamoDB with all three WarmWish tables and GSI1."""
    with mock_aws():
        names = create_tables()
        yield names


@pytest.fixture
def aws_tables(dynamodb_tables: dict[str, str]) -> dict[str, str]:
    """Compatibility name used by the API test suite."""
    return dynamodb_tables


@pytest.fixture
def ddb_client(dynamodb_tables: dict[str, str]) -> Any:
    """Return a boto3 DynamoDB client bound to the active moto tables."""
    return database.client()


def make_event(
    route_key: str,
    sub: str | None = "user-1",
    path_params: dict[str, str] | None = None,
    body: Any = None,
    query: dict[str, str] | None = None,
    request_id: str = "req-test-1",
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Build an API Gateway HTTP API v2 event for handler and router tests."""
    method, _, route_path = route_key.partition(" ")
    raw_path = route_path or "/"
    if path_params:
        for key, val in path_params.items():
            raw_path = raw_path.replace(f"{{{key}}}", val)

    request_context: dict[str, Any] = {
        "requestId": request_id,
        "http": {"method": method or "GET", "path": raw_path},
    }
    if sub is not None:
        request_context["authorizer"] = {"jwt": {"claims": {"sub": sub}}}

    if body is None:
        encoded_body = None
    elif isinstance(body, (dict, list)):
        encoded_body = json.dumps(body)
    else:
        encoded_body = body

    event: dict[str, Any] = {
        "version": "2.0",
        "routeKey": route_key,
        "rawPath": raw_path,
        "headers": headers if headers is not None else {"content-type": "application/json"},
        "pathParameters": dict(path_params) if path_params is not None else {},
        "requestContext": request_context,
        "body": encoded_body,
        "isBase64Encoded": False,
    }
    if query is not None:
        event["queryStringParameters"] = dict(query)
    return event


def make_group(
    *,
    group_id: str = "9f3a1c2b7d4e8a10",
    owner_sub: str = ORGANIZER_SUB,
    group_name: str = "Hostel Secret Santa",
    budget_min: int = 300,
    budget_max: int = 500,
    status: str = GROUP_STATUS_OPEN,
    draw_version: int = 0,
    input_version: int = 0,
    reveal_started_at: str | None = None,
    created_at: str | None = None,
    invite_code: str = "K7M2Q9XW4B",
    invite_code_hash: str | None = None,
    integrity_report: dict[str, Any] | None = None,
    rescue_tasks: list[dict[str, Any]] | None = None,
    put_item: bool = False,
    groupName: str | None = None,
) -> dict[str, Any]:
    """Create a Groups item matching §10 schema and optionally write it to DynamoDB."""
    item: dict[str, Any] = {
        "groupId": group_id,
        "ownerSub": owner_sub,
        "groupName": groupName if groupName is not None else group_name,
        "inviteCodeHash": (
            invite_code_hash
            if invite_code_hash is not None
            else invites.hash_invite_code(group_id, invite_code)
        ),
        "budgetMin": budget_min,
        "budgetMax": budget_max,
        "status": status,
        "drawVersion": draw_version,
        "inputVersion": input_version,
        "revealStartedAt": reveal_started_at,
        "createdAt": created_at or database.now_iso(),
        "integrityReport": integrity_report,
        "rescueTasks": rescue_tasks if rescue_tasks is not None else [],
    }
    if put_item:
        database.client().put_item(
            TableName=database.table_names()["groups"],
            Item=database.serialize_item(item),
        )
    return item


def make_member(
    *,
    group_id: str = "9f3a1c2b7d4e8a10",
    user_sub: str = ORGANIZER_SUB,
    display_name: str = "Asha",
    wishlist: list[str] | None = None,
    exclusions: list[str] | None = None,
    member_status: str = MEMBER_STATUS_ACTIVE,
    joined_at: str | None = None,
    winter_wish: dict[str, Any] | None = None,
    kindness_completed: list[str] | None = None,
    put_item: bool = False,
    displayName: str | None = None,
    memberStatus: str | None = None,
) -> dict[str, Any]:
    """Create a Members item matching §10 schema (with GSI1 keys) and optionally write it."""
    item: dict[str, Any] = {
        "groupId": group_id,
        "userSub": user_sub,
        "displayName": displayName if displayName is not None else display_name,
        "wishlist": wishlist if wishlist is not None else [],
        "exclusions": exclusions if exclusions is not None else [],
        "memberStatus": memberStatus if memberStatus is not None else member_status,
        "joinedAt": joined_at or database.now_iso(),
        "winterWish": winter_wish,
        "kindnessCompleted": kindness_completed if kindness_completed is not None else [],
        "GSI1PK": f"USER#{user_sub}",
        "GSI1SK": f"GROUP#{group_id}",
    }
    if put_item:
        database.client().put_item(
            TableName=database.table_names()["members"],
            Item=database.serialize_item(item),
        )
    return item
