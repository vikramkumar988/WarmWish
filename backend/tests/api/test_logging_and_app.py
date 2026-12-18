"""P2-04 and P2-01: safe logs, lazy routes, CORS preflight, exception mapping."""

import inspect
import json
from pathlib import Path

import pytest

from app import ROUTES, lambda_handler
from services.errors import ApiError
from services.logging import log_event
from services.responses import ok
from tests.conftest import make_event

SECRET = "K7M2Q9XW4B"
WISHLIST = "chocolate-truffle-wishlist"
ASSIGNMENT = "assignment pair secret-body"


def test_log_event_accepts_only_the_safe_fields(capsys):
    params = inspect.signature(log_event).parameters
    assert list(params) == ["request_id", "route_key", "status", "duration_ms", "error_code"]
    assert all(param.kind is inspect.Parameter.KEYWORD_ONLY for param in params.values())
    log_event(request_id="req-1", route_key="GET /groups", status=200, duration_ms=4)
    line = capsys.readouterr().out.strip()
    assert json.loads(line) == {
        "requestId": "req-1",
        "routeKey": "GET /groups",
        "status": 200,
        "durationMs": 4,
    }
    with pytest.raises(TypeError):
        log_event(request_id="req-1", route_key="GET /groups", status=200, duration_ms=1, body={"wishlist": WISHLIST})


def test_log_event_error_code_is_one_json_line(capsys):
    log_event(request_id="req-2", route_key="POST /groups/{id}/join", status=404, duration_ms=2, error_code="INVALID_INVITE")
    logged = capsys.readouterr().out
    assert logged.count("\n") == 1
    payload = json.loads(logged)
    assert payload["errorCode"] == "INVALID_INVITE"
    assert "wishlist" not in logged
    assert "invite" not in payload["errorCode"].lower() or payload["errorCode"] == "INVALID_INVITE"


def test_route_table_matches_contract_and_is_not_imported_at_load():
    source = Path(__file__).resolve().parents[2].joinpath("app.py").read_text(encoding="utf-8")
    assert "import handlers" not in source
    assert "from handlers" not in source
    assert set(ROUTES) == {
        "POST /groups",
        "GET /groups",
        "GET /groups/{id}",
        "PUT /groups/{id}/settings",
        "POST /groups/{id}/invite",
        "POST /groups/{id}/join",
        "GET /groups/{id}/members",
        "GET /groups/{id}/me",
        "PUT /groups/{id}/wishlist",
        "PUT /groups/{id}/exclusions",
        "PUT /groups/{id}/wish",
        "GET /groups/{id}/wishes",
        "GET /groups/{id}/kindness",
        "POST /groups/{id}/kindness",
        "POST /groups/{id}/draw",
        "GET /groups/{id}/integrity",
        "GET /groups/{id}/reveal",
        "POST /groups/{id}/withdraw",
        "GET /groups/{id}/rescue-tasks",
        "POST /groups/{id}/rescue-tasks/{taskId}/resolve",
        "POST /groups/{id}/complete",
    }
    assert ROUTES["POST /groups/{id}/draw"] == "handlers.draw:handle_draw"
    assert ROUTES["GET /groups/{id}/me"] == "handlers.me:get_me"
    assert all(isinstance(target, str) and ":" in target for target in ROUTES.values())


def test_unknown_route_is_404_envelope(capsys):
    event = make_event("GET /nope", "user-1", body={"wishlist": [WISHLIST], "inviteCode": SECRET})
    response = lambda_handler(event, None)
    assert response["statusCode"] == 404
    body = json.loads(response["body"])
    assert body["error"]["code"] == "NOT_FOUND"
    assert body["error"]["requestId"] == "req-test-1"
    assert WISHLIST not in response["body"]
    assert SECRET not in response["body"]
    logged = capsys.readouterr().out
    assert WISHLIST not in logged
    assert SECRET not in logged
    assert json.loads(logged)["errorCode"] == "NOT_FOUND"


def test_lazy_dispatch_and_handler_exception_hides_secrets(monkeypatch, capsys):
    monkeypatch.setitem(ROUTES, "POST /groups", "tests.api.doubles:create_group")
    event = make_event("POST /groups", "user-1", body={"groupName": "Hostel", "inviteCode": SECRET})
    event["headers"]["origin"] = "http://localhost:5173"
    created = lambda_handler(event, None)
    assert created["statusCode"] == 201
    assert json.loads(created["body"])["data"]["sub"] == "user-1"
    assert created["headers"]["Access-Control-Allow-Origin"] == "http://localhost:5173"
    assert SECRET not in capsys.readouterr().out

    monkeypatch.setitem(ROUTES, "POST /groups", "tests.api.doubles:explode")
    exploded = lambda_handler(event, None)
    assert exploded["statusCode"] == 500
    error = json.loads(exploded["body"])["error"]
    assert error["code"] == "INTERNAL_ERROR"
    assert error["message"] == "Something went wrong"
    assert "Traceback" not in exploded["body"]
    assert SECRET not in exploded["body"]
    assert WISHLIST not in exploded["body"]
    assert ASSIGNMENT not in exploded["body"]
    logged = capsys.readouterr().out
    assert SECRET not in logged
    assert WISHLIST not in logged
    assert ASSIGNMENT not in logged
    assert json.loads(logged)["errorCode"] == "INTERNAL_ERROR"


def test_handler_api_error_uses_envelope(monkeypatch, capsys):
    def reject(ctx):
        raise ApiError(409, "GROUP_NOT_OPEN", "This group is not open for that action")

    import tests.api.doubles as doubles

    monkeypatch.setattr(doubles, "create_group", reject, raising=False)
    monkeypatch.setitem(ROUTES, "POST /groups", "tests.api.doubles:create_group")
    response = lambda_handler(make_event("POST /groups", "user-1"), None)
    assert response["statusCode"] == 409
    assert json.loads(response["body"])["error"]["code"] == "GROUP_NOT_OPEN"
    assert json.loads(capsys.readouterr().out)["status"] == 409


def test_options_preflight_skips_jwt_and_rejects_foreign_origin(capsys):
    event = {
        "routeKey": "OPTIONS /groups",
        "headers": {"origin": "http://localhost:5173", "access-control-request-method": "POST"},
        "requestContext": {"requestId": "pre-1", "http": {"method": "OPTIONS", "path": "/groups"}},
        "body": json.dumps({"inviteCode": SECRET, "wishlist": [WISHLIST]}),
    }
    response = lambda_handler(event, None)
    assert response["statusCode"] == 204
    assert response["headers"]["Access-Control-Allow-Origin"] == "http://localhost:5173"
    assert response["headers"]["Access-Control-Allow-Methods"] == "GET,POST,PUT,OPTIONS"
    assert response["headers"]["Access-Control-Allow-Headers"] == "Authorization,Content-Type"
    assert response["body"] == ""
    logged = capsys.readouterr().out
    assert SECRET not in logged
    assert WISHLIST not in logged
    assert json.loads(logged)["status"] == 204

    foreign = dict(event)
    foreign["headers"] = {"origin": "https://evil.example"}
    foreign["requestContext"] = {"requestId": "pre-2", "http": {"method": "OPTIONS", "path": "/groups"}}
    blocked = lambda_handler(foreign, None)
    assert blocked["statusCode"] == 204
    assert "Access-Control-Allow-Origin" not in blocked["headers"]


def test_missing_jwt_on_a_real_route_is_401(capsys):
    response = lambda_handler(make_event("GET /groups", None, body={"sub": "forged"}), None)
    assert response["statusCode"] == 401
    body = json.loads(response["body"])
    assert body["error"]["code"] == "UNAUTHORIZED"
    assert "forged" not in response["body"]
    assert "forged" not in capsys.readouterr().out


def test_ok_helper_still_used_by_doubles():
    response = ok({"ok": True})
    assert json.loads(response["body"])["data"]["ok"] is True
