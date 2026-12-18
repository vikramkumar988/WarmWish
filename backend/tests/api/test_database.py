"""P2-02: DynamoDB helpers against moto. Reads are GetItem or Query, never Scan."""

from pathlib import Path

import pytest

from services.database import (
    ConditionalCheckFailed,
    TransactionCanceled,
    deserialize_item,
    get_group,
    get_member,
    list_members,
    new_id,
    now_iso,
    put_item,
    query_items,
    query_user_memberships,
    table_names,
    transact_write,
    update_item,
)
from tests.conftest import make_group, make_member


def test_source_has_no_scan_call():
    source = Path(__file__).resolve().parents[2].joinpath("services", "database.py").read_text(encoding="utf-8")
    forbidden = "Sca" + "n("
    assert forbidden not in source
    assert ".scan(" not in source
    assert "WarmWishGroups" not in source


def test_table_names_come_from_env(aws_tables):
    assert table_names() == {
        "groups": "WarmWishGroups-dev",
        "members": "WarmWishMembers-dev",
        "assignments": "WarmWishAssignments-dev",
    }


def test_now_iso_and_new_id():
    stamp = now_iso()
    assert len(stamp) == 20
    assert stamp.endswith("Z")
    assert "T" in stamp
    assert len(new_id()) == 16
    assert new_id("t_").startswith("t_")
    assert new_id() != new_id()


def test_put_get_update_round_trip_converts_numbers(aws_tables):
    put_item("groups", make_group(), condition="attribute_not_exists(groupId)")
    loaded = get_group(GROUP_ID := "9f3a1c2b7d4e8a10")
    assert loaded["budgetMin"] == 300
    assert isinstance(loaded["budgetMin"], int)
    assert loaded["revealStartedAt"] is None
    assert loaded["rescueTasks"] == []
    update_item(
        "groups",
        {"groupId": GROUP_ID},
        "SET groupName = :name, budgetMax = :max",
        condition="#status = :open",
        names={"#status": "status"},
        values={":name": "Winter Circle", ":max": 800, ":open": "OPEN"},
    )
    assert get_group(GROUP_ID)["groupName"] == "Winter Circle"
    assert get_group(GROUP_ID)["budgetMax"] == 800
    with pytest.raises(ConditionalCheckFailed):
        put_item("groups", make_group(), condition="attribute_not_exists(groupId)")


def test_list_members_queries_every_status_and_gsi_finds_the_user(aws_tables):
    group_id = "9f3a1c2b7d4e8a10"
    put_item("members", make_member(user_sub="user-organizer"))
    put_item("members", make_member(user_sub="user-left", memberStatus="WITHDRAWN", displayName="Left"))
    rows = list_members(group_id)
    assert {row["userSub"] for row in rows} == {"user-organizer", "user-left"}
    found = query_user_memberships("user-organizer")
    assert len(found) == 1
    assert found[0]["groupId"] == group_id
    assert found[0]["memberStatus"] == "ACTIVE"
    assert query_user_memberships("nobody") == []


def test_query_follows_pagination(aws_tables, monkeypatch):
    pages = [
        {"Items": [{"groupId": {"S": "g1"}, "userSub": {"S": "a"}}], "LastEvaluatedKey": {"groupId": {"S": "g1"}}},
        {"Items": [{"groupId": {"S": "g1"}, "userSub": {"S": "b"}}]},
    ]

    class FakeClient:
        def query(self, **kwargs):
            assert "Scan" not in kwargs
            return pages.pop(0)

    monkeypatch.setattr("services.database.client", lambda: FakeClient())
    rows = query_items("members", "groupId = :groupId", {":groupId": "g1"})
    assert [row["userSub"] for row in rows] == ["a", "b"]
    assert pages == []


def test_transaction_put_and_cancelled_condition(aws_tables):
    group_id = "9f3a1c2b7d4e8a10"
    transact_write(
        [
            {"op": "put", "table": "groups", "item": make_group(), "condition": "attribute_not_exists(groupId)"},
            {"op": "put", "table": "members", "item": make_member(), "condition": "attribute_not_exists(userSub)"},
        ]
    )
    assert get_member(group_id, "user-organizer")["displayName"] == "Asha"
    with pytest.raises(TransactionCanceled) as caught:
        transact_write(
            [
                {
                    "op": "update",
                    "table": "groups",
                    "key": {"groupId": group_id},
                    "update": "SET inputVersion = inputVersion + :one",
                    "condition": "#status = :open",
                    "names": {"#status": "status"},
                    "values": {":one": 1, ":open": "DRAWN"},
                    "item": {"groupName": "should-not-leak"},
                }
            ]
        )
    assert caught.value.reasons
    assert "should-not-leak" not in str(caught.value)
    assert "ConditionalCheckFailed" in caught.value.reasons
    assert get_group(group_id)["inputVersion"] == 0


def test_deserialize_number_map_and_null():
    item = deserialize_item(
        {
            "budgetMin": {"N": "0"},
            "flag": {"BOOL": True},
            "empty": {"NULL": True},
            "nested": {"M": {"n": {"N": "2"}}},
            "tags": {"L": [{"S": "a"}]},
        }
    )
    assert item == {"budgetMin": 0, "flag": True, "empty": None, "nested": {"n": 2}, "tags": ["a"]}
