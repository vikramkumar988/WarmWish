"""DynamoDB access. Table names come from the environment. No table scans (D-09, D-38)."""

import os
import secrets
from datetime import datetime, timezone
from decimal import Decimal

import boto3
from botocore.exceptions import ClientError

_ENV_KEYS = {
    "groups": "GROUPS_TABLE",
    "members": "MEMBERS_TABLE",
    "assignments": "ASSIGNMENTS_TABLE",
}


class ConditionalCheckFailed(Exception):
    """A single-item condition rejected the write. The message stays generic."""


class TransactionCanceled(Exception):
    """A transaction was cancelled. `reasons` holds reason codes only, never item data."""

    def __init__(self, reasons: list[str]):
        self.reasons = reasons
        super().__init__("transaction cancelled")


def table_names() -> dict[str, str]:
    """Logical keys `groups`, `members`, `assignments` → physical table names."""
    names: dict[str, str] = {}
    missing: list[str] = []
    for logical, env_name in _ENV_KEYS.items():
        value = os.environ.get(env_name, "").strip()
        if not value:
            missing.append(env_name)
        else:
            names[logical] = value
    if missing:
        raise RuntimeError("Missing table environment variable: " + ", ".join(missing))
    return names


def client():
    """Low-level DynamoDB client. A new client is created per call so tests can mock it."""
    region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "ap-south-1"
    return boto3.client("dynamodb", region_name=region)


def now_iso() -> str:
    """UTC timestamp `YYYY-MM-DDTHH:MM:SSZ` (D-47)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_id(prefix: str = "") -> str:
    """16 hex chars, optionally prefixed. Same width as `groupId`."""
    return f"{prefix}{secrets.token_hex(8)}"


def get_group(group_id: str, consistent: bool = False) -> dict | None:
    return _get_item("groups", {"groupId": group_id}, consistent=consistent)


def get_member(group_id: str, sub: str, consistent: bool = False) -> dict | None:
    return _get_item("members", {"groupId": group_id, "userSub": sub}, consistent=consistent)


def list_members(group_id: str, consistent: bool = False) -> list[dict]:
    """Every member row for the group (all statuses). Query by partition key, paginated."""
    return query_items(
        "members",
        "groupId = :groupId",
        {":groupId": group_id},
        consistent=consistent,
    )


def query_user_memberships(sub: str) -> list[dict]:
    """Membership index rows for one user. Query on GSI1, never a scan."""
    return query_items(
        "members",
        "GSI1PK = :pk",
        {":pk": f"USER#{sub}"},
        index_name="GSI1",
    )


def query_items(
    table: str,
    key_condition: str,
    values: dict,
    *,
    index_name: str | None = None,
    names: dict | None = None,
    consistent: bool = False,
) -> list[dict]:
    """Key-condition query with pagination. Pass `index_name` for a GSI."""
    if index_name and consistent:
        raise ValueError("index queries do not support consistent reads")
    kwargs: dict = {
        "TableName": table_names()[table],
        "KeyConditionExpression": key_condition,
        "ExpressionAttributeValues": {key: serialize_value(value) for key, value in values.items()},
    }
    if names:
        kwargs["ExpressionAttributeNames"] = names
    if index_name:
        kwargs["IndexName"] = index_name
    elif consistent:
        kwargs["ConsistentRead"] = True
    items: list[dict] = []
    while True:
        response = client().query(**kwargs)
        items.extend(deserialize_item(raw) for raw in response.get("Items") or [])
        start_key = response.get("LastEvaluatedKey")
        if not start_key:
            return items
        kwargs["ExclusiveStartKey"] = start_key


def put_item(table: str, item: dict, *, condition: str | None = None) -> None:
    request = {"TableName": table_names()[table], "Item": serialize_item(item)}
    if condition:
        request["ConditionExpression"] = condition
    _call_write(client().put_item, **request)


def update_item(
    table: str,
    key: dict,
    update_expression: str,
    *,
    condition: str | None = None,
    names: dict | None = None,
    values: dict | None = None,
) -> None:
    request = {
        "TableName": table_names()[table],
        "Key": serialize_item(key),
        "UpdateExpression": update_expression,
    }
    if condition:
        request["ConditionExpression"] = condition
    if names:
        request["ExpressionAttributeNames"] = names
    if values:
        request["ExpressionAttributeValues"] = {placeholder: serialize_value(value) for placeholder, value in values.items()}
    _call_write(client().update_item, **request)


def delete_item(table: str, key: dict, *, condition: str | None = None) -> None:
    request = {"TableName": table_names()[table], "Key": serialize_item(key)}
    if condition:
        request["ConditionExpression"] = condition
    _call_write(client().delete_item, **request)


def transact_write(actions: list[dict]) -> None:
    """Run one TransactWriteItems call.

    Each action is `{"op": "put"|"update"|"delete", "table": "groups"|"members"|"assignments", ...}`.
    `put` takes `item` and optional `condition`.
    `update` takes `key`, `update`, and optional `condition`, `names`, `values`.
    `delete` takes `key` and optional `condition`.
    Values are plain Python; this function serialises them.
    """
    try:
        client().transact_write_items(TransactItems=[_transact_item(action) for action in actions])
    except ClientError as exc:
        if _error_code(exc) == "TransactionCanceledException":
            raise TransactionCanceled(_cancellation_codes(exc)) from None
        raise


def serialize_item(item: dict) -> dict:
    return {key: serialize_value(value) for key, value in item.items()}


def deserialize_item(item: dict) -> dict:
    return {key: deserialize_value(value) for key, value in item.items()}


def serialize_value(value):
    if isinstance(value, bool):
        return {"BOOL": value}
    if isinstance(value, int):
        return {"N": str(value)}
    if isinstance(value, Decimal):
        integral = value.to_integral_value()
        if value != integral:
            raise TypeError("only whole numbers can be stored")
        return {"N": str(int(integral))}
    if isinstance(value, str):
        return {"S": value}
    if value is None:
        return {"NULL": True}
    if isinstance(value, list):
        return {"L": [serialize_value(item) for item in value]}
    if isinstance(value, dict):
        return {"M": serialize_item(value)}
    raise TypeError("unsupported DynamoDB value")


def deserialize_value(value: dict):
    if "S" in value:
        return value["S"]
    if "N" in value:
        number = Decimal(value["N"])
        integral = number.to_integral_value()
        if number != integral:
            raise TypeError("only whole numbers can be read")
        return int(integral)
    if "BOOL" in value:
        return bool(value["BOOL"])
    if "NULL" in value:
        return None
    if "L" in value:
        return [deserialize_value(item) for item in value["L"]]
    if "M" in value:
        return deserialize_item(value["M"])
    raise TypeError("unsupported DynamoDB attribute")


def _get_item(table: str, key: dict, *, consistent: bool) -> dict | None:
    response = client().get_item(
        TableName=table_names()[table],
        Key=serialize_item(key),
        ConsistentRead=consistent,
    )
    raw = response.get("Item")
    if not raw:
        return None
    return deserialize_item(raw)


def _transact_item(action: dict) -> dict:
    op = action.get("op")
    table_name = table_names()[action["table"]]
    if op == "put":
        entry: dict = {"TableName": table_name, "Item": serialize_item(action["item"])}
        if action.get("condition"):
            entry["ConditionExpression"] = action["condition"]
        return {"Put": entry}
    if op == "update":
        entry = {
            "TableName": table_name,
            "Key": serialize_item(action["key"]),
            "UpdateExpression": action["update"],
        }
        if action.get("condition"):
            entry["ConditionExpression"] = action["condition"]
        if action.get("names"):
            entry["ExpressionAttributeNames"] = action["names"]
        if action.get("values"):
            entry["ExpressionAttributeValues"] = {
                placeholder: serialize_value(raw) for placeholder, raw in action["values"].items()
            }
        return {"Update": entry}
    if op == "delete":
        entry = {"TableName": table_name, "Key": serialize_item(action["key"])}
        if action.get("condition"):
            entry["ConditionExpression"] = action["condition"]
        return {"Delete": entry}
    raise ValueError("unknown transaction op")


def _call_write(operation, **request) -> None:
    try:
        operation(**request)
    except ClientError as exc:
        if _error_code(exc) == "ConditionalCheckFailedException":
            raise ConditionalCheckFailed() from None
        raise


def _error_code(exc: ClientError) -> str:
    return str(exc.response.get("Error", {}).get("Code", ""))


def _cancellation_codes(exc: ClientError) -> list[str]:
    response = exc.response or {}
    reasons = response.get("CancellationReasons")
    if not reasons:
        reasons = response.get("Error", {}).get("CancellationReasons") or []
    codes: list[str] = []
    for reason in reasons:
        if isinstance(reason, dict):
            codes.append(str(reason.get("Code") or "None"))
        else:
            codes.append("None")
    return codes
