"""Confidential Assignments table data-access layer (Part 4 only).

Only this module may read or write the DynamoDB Assignments table.
"""

from __future__ import annotations

from typing import Any

from services import database


def get_own(
    group_id: str,
    giver_sub: str,
    *,
    consistent: bool = False,
) -> dict[str, Any] | None:
    """Fetch only the caller's own assignment row keyed by (groupId, giverSub)."""
    resp = database.client().get_item(
        TableName=database.table_names()["assignments"],
        Key={"groupId": {"S": group_id}, "giverSub": {"S": giver_sub}},
        ConsistentRead=consistent,
    )
    raw = resp.get("Item")
    return database.deserialize_item(raw) if raw else None


def build_put_item(
    group_id: str,
    giver_sub: str,
    recipient_sub: str,
    draw_version: int,
    created_at: str,
) -> dict[str, Any]:
    """Build a transact_write Put action for one assignment row."""
    return {
        "op": "put",
        "table": "assignments",
        "item": {
            "groupId": group_id,
            "giverSub": giver_sub,
            "recipientSub": recipient_sub,
            "drawVersion": draw_version,
            "createdAt": created_at,
        },
    }


def build_delete_item(group_id: str, giver_sub: str) -> dict[str, Any]:
    """Build a transact_write Delete action for one assignment row."""
    return {
        "op": "delete",
        "table": "assignments",
        "key": {
            "groupId": group_id,
            "giverSub": giver_sub,
        },
    }


def query_all_keys_for_group(
    group_id: str,
    *,
    consistent: bool = True,
) -> list[dict[str, str]]:
    """Query all assignment keys (groupId, giverSub) for a group (internal delete use only).

    Projects only key attributes so recipientSub is never read.
    """
    ddb = database.client()
    table_name = database.table_names()["assignments"]
    keys: list[dict[str, str]] = []
    kwargs: dict[str, Any] = {
        "TableName": table_name,
        "KeyConditionExpression": "groupId = :gid",
        "ExpressionAttributeValues": {":gid": {"S": group_id}},
        "ProjectionExpression": "groupId, giverSub",
        "ConsistentRead": consistent,
    }
    while True:
        resp = ddb.query(**kwargs)
        for raw in resp.get("Items", []):
            item = database.deserialize_item(raw)
            keys.append({"groupId": item["groupId"], "giverSub": item["giverSub"]})
        last_key = resp.get("LastEvaluatedKey")
        if not last_key:
            break
        kwargs["ExclusiveStartKey"] = last_key
    return keys
