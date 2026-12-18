"""DynamoDB helpers, serialization, and ID/timestamp utilities (INTERFACES.md §10–§11)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime, timezone
from decimal import Decimal
import os
import secrets
from typing import Any

_SERIALIZER: Any = None
_DESERIALIZER: Any = None


def _serializer() -> Any:
    global _SERIALIZER
    if _SERIALIZER is None:
        from boto3.dynamodb.types import TypeSerializer

        _SERIALIZER = TypeSerializer()
    return _SERIALIZER


def _deserializer() -> Any:
    global _DESERIALIZER
    if _DESERIALIZER is None:
        from boto3.dynamodb.types import TypeDeserializer

        _DESERIALIZER = TypeDeserializer()
    return _DESERIALIZER


def table_names() -> dict[str, str]:
    """Return table names from the Lambda environment (D-09); never guess names."""
    names = {
        "groups": os.environ.get("GROUPS_TABLE"),
        "members": os.environ.get("MEMBERS_TABLE"),
        "assignments": os.environ.get("ASSIGNMENTS_TABLE"),
    }
    missing = [key for key, value in names.items() if not value]
    if missing:
        raise RuntimeError(f"Missing DynamoDB table environment variables: {', '.join(missing)}")
    return {key: value for key, value in names.items() if value is not None}


def client() -> Any:
    """Return a low-level boto3 DynamoDB client (supports transactions and moto)."""
    import boto3

    return boto3.client("dynamodb")


def now_iso() -> str:
    """Return current UTC timestamp formatted as YYYY-MM-DDTHH:MM:SSZ."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_id(prefix: str = "") -> str:
    """Generate a random 16-hex-char identifier, optionally prefixed."""
    token = secrets.token_hex(8)
    return f"{prefix}{token}" if prefix else token


def from_decimal(value: Any) -> Any:
    """Recursively convert DynamoDB Decimal numbers to int (or float if fractional)."""
    if isinstance(value, Decimal):
        return int(value) if value == int(value) else float(value)
    if isinstance(value, list):
        return [from_decimal(item) for item in value]
    if isinstance(value, tuple):
        return [from_decimal(item) for item in value]
    if isinstance(value, set):
        return {from_decimal(item) for item in value}
    if isinstance(value, dict):
        return {k: from_decimal(v) for k, v in value.items()}
    return value


def serialize_value(value: Any) -> dict[str, Any]:
    """Serialize a Python value into a DynamoDB AttributeValue dict."""
    return _serializer().serialize(value)


def serialize_item(item: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Serialize a plain Python dict into a DynamoDB low-level item map."""
    serializer = _serializer()
    return {key: serializer.serialize(val) for key, val in item.items()}


def deserialize_item(item: Mapping[str, Any]) -> dict[str, Any]:
    """Deserialize a DynamoDB low-level item map into plain Python types."""
    plain = _deserializer().deserialize({"M": dict(item)})
    return from_decimal(plain)


def get_group(group_id: str, consistent: bool = False) -> dict[str, Any] | None:
    """Fetch a single Groups item by groupId, or None if not found."""
    resp = client().get_item(
        TableName=table_names()["groups"],
        Key={"groupId": {"S": group_id}},
        ConsistentRead=consistent,
    )
    raw = resp.get("Item")
    return deserialize_item(raw) if raw else None


def get_member(group_id: str, sub: str, consistent: bool = False) -> dict[str, Any] | None:
    """Fetch a single Members item by (groupId, userSub), or None if not found."""
    resp = client().get_item(
        TableName=table_names()["members"],
        Key={"groupId": {"S": group_id}, "userSub": {"S": sub}},
        ConsistentRead=consistent,
    )
    raw = resp.get("Item")
    return deserialize_item(raw) if raw else None


def list_members(group_id: str, consistent: bool = False) -> list[dict[str, Any]]:
    """Query all Members items for a group across all statuses (paginated, no Scan)."""
    ddb = client()
    members_table = table_names()["members"]
    members: list[dict[str, Any]] = []
    kwargs: dict[str, Any] = {
        "TableName": members_table,
        "KeyConditionExpression": "groupId = :gid",
        "ExpressionAttributeValues": {":gid": {"S": group_id}},
        "ConsistentRead": consistent,
    }
    while True:
        resp = ddb.query(**kwargs)
        for raw in resp.get("Items", []):
            members.append(deserialize_item(raw))
        last_key = resp.get("LastEvaluatedKey")
        if not last_key:
            break
        kwargs["ExclusiveStartKey"] = last_key
    return members


def query_user_memberships(sub: str) -> list[dict[str, Any]]:
    """Query GSI1 for a user's memberships (GSI1PK = USER#<sub>, paginated, no Scan)."""
    ddb = client()
    members_table = table_names()["members"]
    items: list[dict[str, Any]] = []
    kwargs: dict[str, Any] = {
        "TableName": members_table,
        "IndexName": "GSI1",
        "KeyConditionExpression": "GSI1PK = :pk",
        "ExpressionAttributeValues": {":pk": {"S": f"USER#{sub}"}},
    }
    while True:
        resp = ddb.query(**kwargs)
        for raw in resp.get("Items", []):
            items.append(deserialize_item(raw))
        last_key = resp.get("LastEvaluatedKey")
        if not last_key:
            break
        kwargs["ExclusiveStartKey"] = last_key
    return items


def batch_get_groups(group_ids: Iterable[str]) -> dict[str, dict[str, Any]]:
    """Batch-fetch Groups items by groupId (chunks of 100, handles UnprocessedKeys)."""
    unique_ids = list(dict.fromkeys(group_ids))
    if not unique_ids:
        return {}

    ddb = client()
    groups_table = table_names()["groups"]
    results: dict[str, dict[str, Any]] = {}

    for idx in range(0, len(unique_ids), 100):
        chunk = unique_ids[idx : idx + 100]
        request_items: dict[str, Any] = {
            groups_table: {"Keys": [{"groupId": {"S": gid}} for gid in chunk]}
        }
        while request_items:
            resp = ddb.batch_get_item(RequestItems=request_items)
            for raw in resp.get("Responses", {}).get(groups_table, []):
                item = deserialize_item(raw)
                results[item["groupId"]] = item
            request_items = resp.get("UnprocessedKeys") or {}

    return results


class ConditionalCheckFailed(Exception):
    """A conditional DynamoDB write did not match its expected state."""


class TransactionCanceled(Exception):
    """A DynamoDB transaction was canceled; reasons contain codes only."""

    def __init__(self, reasons: list[str]):
        self.reasons = reasons
        super().__init__(f"DynamoDB transaction canceled: {', '.join(reasons)}")


def _table_name(table: str) -> str:
    try:
        return table_names()[table]
    except KeyError as exc:
        raise ValueError(f"Unknown logical table: {table}") from exc


def _serialize_values(values: Mapping[str, Any] | None) -> dict[str, Any]:
    return {name: serialize_value(value) for name, value in (values or {}).items()}


def put_item(
    table: str,
    item: Mapping[str, Any],
    *,
    condition: str | None = None,
    names: Mapping[str, str] | None = None,
    values: Mapping[str, Any] | None = None,
) -> None:
    """Put one item, optionally requiring a condition to hold."""
    request: dict[str, Any] = {"TableName": _table_name(table), "Item": serialize_item(item)}
    if condition:
        request["ConditionExpression"] = condition
    if names:
        request["ExpressionAttributeNames"] = dict(names)
    if values:
        request["ExpressionAttributeValues"] = _serialize_values(values)
    try:
        client().put_item(**request)
    except Exception as exc:
        if getattr(exc, "response", {}).get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            raise ConditionalCheckFailed("DynamoDB condition failed") from exc
        raise


def update_item(
    table: str,
    key: Mapping[str, Any],
    update: str,
    *,
    condition: str | None = None,
    names: Mapping[str, str] | None = None,
    values: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Update one item with optional condition, aliases, and expression values."""
    request: dict[str, Any] = {
        "TableName": _table_name(table),
        "Key": serialize_item(key),
        "UpdateExpression": update,
        "ReturnValues": "ALL_NEW",
    }
    if condition:
        request["ConditionExpression"] = condition
    if names:
        request["ExpressionAttributeNames"] = dict(names)
    if values:
        request["ExpressionAttributeValues"] = _serialize_values(values)
    try:
        response = client().update_item(**request)
    except Exception as exc:
        if getattr(exc, "response", {}).get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            raise ConditionalCheckFailed("DynamoDB condition failed") from exc
        raise
    attributes = response.get("Attributes")
    return deserialize_item(attributes) if attributes else {}


def query_items(
    table: str,
    key_condition: str,
    values: Mapping[str, Any],
    *,
    index_name: str | None = None,
    consistent: bool = False,
) -> list[dict[str, Any]]:
    """Query by key and follow pagination; this helper never calls Scan."""
    request: dict[str, Any] = {
        "TableName": _table_name(table),
        "KeyConditionExpression": key_condition,
        "ExpressionAttributeValues": _serialize_values(values),
        "ConsistentRead": consistent,
    }
    if index_name:
        request["IndexName"] = index_name
    rows: list[dict[str, Any]] = []
    ddb = client()
    while True:
        response = ddb.query(**request)
        rows.extend(deserialize_item(row) for row in response.get("Items", []))
        key = response.get("LastEvaluatedKey")
        if not key:
            return rows
        request["ExclusiveStartKey"] = key


def transact_write(actions: list[Mapping[str, Any]]) -> None:
    """Execute put/update/delete actions atomically; expose cancellation codes only."""
    requests: list[dict[str, Any]] = []
    for action in actions:
        op = action.get("op")
        request: dict[str, Any] = {"TableName": _table_name(str(action.get("table", "")))}
        if op == "put":
            request["Item"] = serialize_item(action["item"])
        elif op in {"update", "delete"}:
            request["Key"] = serialize_item(action["key"])
            if op == "update":
                request["UpdateExpression"] = action["update"]
        else:
            raise ValueError(f"Unsupported transaction operation: {op}")
        if action.get("condition"):
            request["ConditionExpression"] = action["condition"]
        if action.get("names"):
            request["ExpressionAttributeNames"] = dict(action["names"])
        if action.get("values"):
            request["ExpressionAttributeValues"] = _serialize_values(action["values"])
        kind = {"put": "Put", "update": "Update", "delete": "Delete"}[op]
        requests.append({kind: request})
    try:
        client().transact_write_items(TransactItems=requests)
    except Exception as exc:
        response = getattr(exc, "response", {})
        if response.get("Error", {}).get("Code") == "TransactionCanceledException":
            reasons = [
                "ConditionalCheckFailed"
                if r.get("Code", "").startswith("ConditionalCheckFailed")
                else r.get("Code", "None")
                for r in response.get("CancellationReasons", [])
            ]
            raise TransactionCanceled(reasons) from exc
        raise
