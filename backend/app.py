"""Single Lambda entrypoint. Routes are lazy strings so Part 4 is not imported here (D-17)."""

import importlib
import os
import time

from services.context import build_context
from services.errors import ApiError
from services.logging import log_event
from services.responses import error_response

# routeKey → "module:function". Handlers are imported only when that route is called.
ROUTES: dict[str, str] = {
    "POST /groups": "handlers.groups:create_group",
    "GET /groups": "handlers.groups:list_groups",
    "GET /groups/{id}": "handlers.groups:get_group",
    "PUT /groups/{id}/settings": "handlers.groups:update_settings",
    "POST /groups/{id}/invite": "handlers.groups:rotate_invite",
    "POST /groups/{id}/join": "handlers.members:join_group",
    "GET /groups/{id}/members": "handlers.members:list_members",
    "GET /groups/{id}/me": "handlers.me:get_me",
    "PUT /groups/{id}/wishlist": "handlers.wishlist:put_wishlist",
    "PUT /groups/{id}/exclusions": "handlers.exclusions:put_exclusions",
    "PUT /groups/{id}/wish": "handlers.wish:put_wish",
    "GET /groups/{id}/wishes": "handlers.wish:get_wishes",
    "GET /groups/{id}/kindness": "handlers.kindness:get_kindness",
    "POST /groups/{id}/kindness": "handlers.kindness:post_kindness",
    "POST /groups/{id}/draw": "handlers.draw:handle_draw",
    "GET /groups/{id}/integrity": "handlers.draw:get_integrity",
    "GET /groups/{id}/reveal": "handlers.reveal:handle_reveal",
    "POST /groups/{id}/withdraw": "handlers.withdraw:handle_withdraw",
    "GET /groups/{id}/rescue-tasks": "handlers.lifecycle:list_rescue_tasks",
    "POST /groups/{id}/rescue-tasks/{taskId}/resolve": "handlers.lifecycle:resolve_rescue_task",
    "POST /groups/{id}/complete": "handlers.lifecycle:complete_group",
}

_DEFAULT_ORIGINS = "http://localhost:5173"
_ALLOWED_METHODS = "GET,POST,PUT,OPTIONS"
_ALLOWED_HEADERS = "Authorization,Content-Type"


def lambda_handler(event, context):
    """Dispatch one HTTP API event. Always logs exactly one safe line."""
    started = time.perf_counter()
    request_id = _request_id(event, context)
    route_key = _route_key(event)
    status = 500
    error_code = "INTERNAL_ERROR"
    try:
        if _method(event) == "OPTIONS":
            response = _preflight(event)
        else:
            ctx = build_context(event if isinstance(event, dict) else {})
            request_id = ctx.request_id
            route_key = ctx.route_key
            handler = _resolve(route_key)
            if handler is None:
                raise ApiError(404, "NOT_FOUND", "Not found")
            response = handler(ctx)
            if not isinstance(response, dict) or "statusCode" not in response:
                raise RuntimeError("handler returned an invalid response")
        response = _with_cors(response, event if isinstance(event, dict) else {})
        status = int(response["statusCode"])
        error_code = None
        return response
    except ApiError as error:
        status = error.status
        error_code = error.code
        return _with_cors(error_response(error, request_id), event if isinstance(event, dict) else {})
    except Exception:
        status = 500
        error_code = "INTERNAL_ERROR"
        internal = ApiError(500, "INTERNAL_ERROR", "Something went wrong")
        return _with_cors(error_response(internal, request_id), event if isinstance(event, dict) else {})
    finally:
        duration_ms = int((time.perf_counter() - started) * 1000)
        log_event(
            request_id=request_id,
            route_key=route_key,
            status=status,
            duration_ms=duration_ms,
            error_code=error_code,
        )


def _resolve(route_key: str):
    target = ROUTES.get(route_key)
    if not target:
        return None
    module_name, function_name = target.split(":", 1)
    module = importlib.import_module(module_name)
    return getattr(module, function_name)


def _preflight(event: dict) -> dict:
    """Browser CORS preflight. No JWT is required, and the request is not logged beyond the route."""
    headers = {
        "Access-Control-Allow-Methods": _ALLOWED_METHODS,
        "Access-Control-Allow-Headers": _ALLOWED_HEADERS,
        "Access-Control-Max-Age": "600",
    }
    origin = _allowed_origin(event)
    if origin:
        headers["Access-Control-Allow-Origin"] = origin
        headers["Vary"] = "Origin"
    return {"statusCode": 204, "headers": headers, "body": ""}


def _with_cors(response: dict, event: dict) -> dict:
    headers = dict(response.get("headers") or {})
    origin = _allowed_origin(event)
    if origin:
        headers["Access-Control-Allow-Origin"] = origin
        headers["Vary"] = "Origin"
    updated = dict(response)
    updated["headers"] = headers
    return updated


def _allowed_origin(event: dict) -> str | None:
    origin = _header(event, "origin")
    if not origin or origin == "*":
        return None
    if origin in _allowed_origins():
        return origin
    return None


def _allowed_origins() -> set[str]:
    raw = os.environ.get("CORS_ALLOWED_ORIGINS", _DEFAULT_ORIGINS)
    return {item.strip() for item in raw.split(",") if item.strip() and item.strip() != "*"}


def _header(event: dict, name: str) -> str | None:
    headers = event.get("headers") if isinstance(event, dict) else None
    if not isinstance(headers, dict):
        return None
    for key, value in headers.items():
        if isinstance(key, str) and key.lower() == name and isinstance(value, str):
            return value
    return None


def _method(event) -> str:
    if not isinstance(event, dict):
        return ""
    request_context = event.get("requestContext")
    if isinstance(request_context, dict):
        http = request_context.get("http")
        if isinstance(http, dict) and isinstance(http.get("method"), str):
            return http["method"].upper()
    route_key = event.get("routeKey")
    if isinstance(route_key, str) and " " in route_key:
        return route_key.split(" ", 1)[0].upper()
    return ""


def _route_key(event) -> str:
    if isinstance(event, dict) and isinstance(event.get("routeKey"), str):
        return event["routeKey"]
    return ""


def _request_id(event, context) -> str:
    if isinstance(event, dict):
        request_context = event.get("requestContext")
        if isinstance(request_context, dict):
            request_id = request_context.get("requestId")
            if isinstance(request_id, str) and request_id.strip():
                return request_id.strip()
    aws_request_id = getattr(context, "aws_request_id", None)
    if isinstance(aws_request_id, str) and aws_request_id.strip():
        return aws_request_id.strip()
    return "unknown"
