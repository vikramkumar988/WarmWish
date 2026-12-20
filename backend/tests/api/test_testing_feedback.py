"""Regression tests for private kindness lists and completed-group controls."""

import json

from app import lambda_handler
from services import database
from tests.conftest import ORGANIZER_SUB, make_event, make_group, make_member

GID = "feedback-group"


def call(route, sub=ORGANIZER_SUB, body=None):
    response = lambda_handler(make_event(route, sub, {"id": GID}, body))
    return response["statusCode"], json.loads(response["body"])


def seed(status="OPEN"):
    make_group(group_id=GID, status=status, put_item=True)
    for sub in (ORGANIZER_SUB, "member"):
        make_member(group_id=GID, user_sub=sub, put_item=True)


def test_private_list_progress_and_edit(aws_tables):
    seed()
    get = "GET /groups/{id}/kindness"
    post = "POST /groups/{id}/kindness"
    put = "PUT /groups/{id}/kindness"
    initial = call(get)[1]["data"]
    assert len(initial["challenges"]) == 8
    assert call(post, body={"challengeId": "kc-01"})[0] == 200
    assert call(get)[1]["data"]["completedChallengeIds"] == ["kc-01"]
    assert call(get, "member")[1]["data"]["completedChallengeIds"] == []
    tasks = [{"id": "kc-01", "title": "A message"}, {"id": "custom-" + "a" * 32, "title": "Help a neighbour"}]
    status, payload = call(put, body={"tasks": tasks, "version": 0})
    assert status == 200 and payload["data"]["version"] == 1
    assert call(put, body={"tasks": [], "version": 0})[0] == 409
    assert call(post, body={"challengeId": tasks[1]["id"]})[0] == 200
    assert call(get)[1]["data"]["completedChallengeIds"] == ["kc-01", tasks[1]["id"]]
    assert call(put, body={"tasks": [], "version": 1})[0] == 200
    assert call(get)[1]["data"]["completedChallengeIds"] == []
    assert call(post, body={"challengeId": "kc-01"})[0] == 400
    assert len(call(get, "member")[1]["data"]["challenges"]) == 8
    assert call(put, "outsider", {"tasks": [], "version": 0})[0] == 404


def test_completed_group_leave_is_personal(aws_tables):
    seed("COMPLETED")
    status, payload = call("POST /groups/{id}/withdraw")
    assert status == 200 and payload["data"]["outcome"] == "LEFT_COMPLETED"
    assert database.get_member(GID, ORGANIZER_SUB, consistent=True)["memberStatus"] == "WITHDRAWN"
    assert call("GET /groups/{id}", "member")[0] == 200
    assert call("GET /groups/{id}")[0] == 404


def test_only_host_can_delete_completed_group_and_records(aws_tables):
    seed("COMPLETED")
    database.put_item("assignments", {"groupId": GID, "giverSub": ORGANIZER_SUB, "recipientSub": "member"})
    route = "DELETE /groups/{id}"
    assert call(route, "outsider")[0] == 404
    assert call(route, "member")[0] == 403
    assert call(route)[0] == 200
    assert database.get_group(GID, consistent=True) is None
    assert database.list_members(GID, consistent=True) == []
    assert database.client().query(
        TableName=database.table_names()["assignments"], KeyConditionExpression="groupId = :gid",
        ExpressionAttributeValues={":gid": {"S": GID}},
    )["Items"] == []


def test_open_group_cannot_be_deleted(aws_tables):
    seed()
    assert call("DELETE /groups/{id}")[0] == 409
