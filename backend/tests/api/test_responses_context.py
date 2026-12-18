"""P2-01: error envelope, success envelope, and JWT request context."""

import base64
import inspect
import json

import pytest

from services.context import RequestContext, build_context, jwt_sub
from services.errors import ApiError
from services.responses import error_response, ok
from tests.conftest import make_event


def test_ok_envelope():
    response = ok({"groupId": "abc"}, status=201)
    assert response["statusCode"] == 201
    assert response["headers"] == {"Content-Type": "application/json"}
    assert json.loads(response["body"]) == {"data": {"groupId": "abc"}}


def test_error_envelope_includes_details_without_a_trace():
    error = ApiError(400, "VALIDATION_ERROR", "The request is invalid", details={"groupName": "too short"})
    response = error_response(error, "req-9")
    assert response["statusCode"] == 400
    body = json.loads(response["body"])
    assert body == {
        "error": {
            "code": "VALIDATION_ERROR",
            "message": "The request is invalid",
            "requestId": "req-9",
            "details": {"groupName": "too short"},
        }
    }
    assert "Traceback" not in response["body"]


def test_api_error_signature():
    params = list(inspect.signature(ApiError.__init__).parameters)
    assert params == ["self", "status", "code", "message", "details"]


def test_context_reads_sub_route_and_group_id():
    event = make_event(
        "GET /groups/{id}",
        "user-1",
        path_params={"id": "group-1", "sub": "path-sub"},
        query={"sub": "query-sub"},
        body={"sub": "body-sub", "displayName": "Asha"},
    )
    ctx = build_context(event)
    assert isinstance(ctx, RequestContext)
    assert ctx.sub == "user-1"
    assert ctx.route_key == "GET /groups/{id}"
    assert ctx.request_id == "req-test-1"
    assert ctx.group_id == "group-1"
    assert ctx.query == {"sub": "query-sub"}
    assert ctx.body["sub"] == "body-sub"
    assert jwt_sub(event) == "user-1"


def test_missing_jwt_sub_is_401_even_if_body_has_sub():
    event = make_event("POST /groups", None, body={"sub": "forged", "userSub": "forged"})
    with pytest.raises(ApiError) as caught:
        build_context(event)
    assert caught.value.status == 401
    assert caught.value.code == "UNAUTHORIZED"
    assert "forged" not in caught.value.message


def test_empty_body_is_object_and_invalid_json_is_validation_error():
    empty = build_context(make_event("POST /groups", "user-1"))
    assert empty.body == {}
    null_body = build_context(make_event("POST /groups", "user-1", body="null"))
    assert null_body.body == {}
    with pytest.raises(ApiError) as bad_json:
        build_context(make_event("POST /groups", "user-1", body="{"))
    assert bad_json.value.code == "VALIDATION_ERROR"
    assert bad_json.value.details == {"body": "invalid"}
    with pytest.raises(ApiError) as bad_type:
        build_context(make_event("POST /groups", "user-1", body="[]"))
    assert bad_type.value.details == {"body": "must be an object"}


def test_base64_json_body_decodes():
    encoded = base64.b64encode(b'{"displayName":"Asha"}').decode("ascii")
    event = make_event("POST /groups", "user-1", body=encoded)
    event["isBase64Encoded"] = True
    ctx = build_context(event)
    assert ctx.body == {"displayName": "Asha"}


def test_group_id_requires_path_id():
    ctx = build_context(make_event("GET /groups/{id}", "user-1", path_params={"groupId": "other"}))
    with pytest.raises(ApiError) as caught:
        _ = ctx.group_id
    assert caught.value.details == {"id": "required"}
