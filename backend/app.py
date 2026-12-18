"""WarmWish AWS Lambda entry point, router, request context, and response helpers."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from decimal import Decimal
import importlib
import json
import logging
import os
import time
from typing import Any, Callable, Mapping

_logger = logging.getLogger("warmwish")
if not _logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(message)s"))
    _logger.addHandler(_handler)
_logger.setLevel(logging.INFO)
_logger.propagate = False


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


class ApiError(Exception):
    """Domain/HTTP error mapped to the standard WarmWish error envelope."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details


# ---------------------------------------------------------------------------
# Lazy Route Table (docs/INTERFACES.md §12)
# ---------------------------------------------------------------------------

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


def resolve_handler(route_key: str) -> Callable[[RequestContext], dict[str, Any]]:
    """Lazily import and return the handler callable for a routeKey."""
    target = ROUTES.get(route_key)
    if target is None:
        raise ApiError(404, "NOT_FOUND", "Route not found")
    module_name, func_name = target.split(":", 1)
    module = importlib.import_module(module_name)
    handler = getattr(module, func_name)
    return handler


# ---------------------------------------------------------------------------
# Response & CORS Helpers
# ---------------------------------------------------------------------------

_ALLOWED_METHODS = "GET,POST,PUT,DELETE,OPTIONS"
_ALLOWED_HEADERS = "Authorization,Content-Type,X-Request-Id"


def _cors_headers(origin: str | None = None) -> dict[str, str]:
    configured = os.environ.get("CORS_ALLOW_ORIGIN", "*")
    allow_origin = configured if configured == "*" or not origin else configured
    headers = {
        "Access-Control-Allow-Origin": allow_origin,
        "Access-Control-Allow-Methods": _ALLOWED_METHODS,
        "Access-Control-Allow-Headers": _ALLOWED_HEADERS,
        "Access-Control-Max-Age": "300",
    }
    if allow_origin != "*":
        headers["Vary"] = "Origin"
    return headers


def _json_default(value: Any) -> Any:
    if isinstance(value, Decimal):
        return int(value) if value == int(value) else float(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def _json_dumps(payload: Any) -> str:
    return json.dumps(payload, default=_json_default, separators=(",", ":"))


def ok(data: dict[str, Any], status: int = 200) -> dict[str, Any]:
    """Build a Lambda proxy success response using the standard envelope."""
    headers = {
        "Content-Type": "application/json",
        **_cors_headers(),
    }
    return {
        "statusCode": status,
        "headers": headers,
        "body": _json_dumps({"data": data}),
    }


def error_response(err: ApiError, request_id: str) -> dict[str, Any]:
    """Build a Lambda proxy error response using the standard envelope."""
    error_body: dict[str, Any] = {
        "code": err.code,
        "message": err.message,
        "requestId": request_id,
    }
    if err.details is not None:
        error_body["details"] = err.details

    headers = {
        "Content-Type": "application/json",
        **_cors_headers(),
    }
    return {
        "statusCode": err.status,
        "headers": headers,
        "body": _json_dumps({"error": error_body}),
    }


def preflight_response(origin: str | None = None) -> dict[str, Any]:
    """Build a CORS preflight response for OPTIONS requests."""
    return {
        "statusCode": 204,
        "headers": _cors_headers(origin),
        "body": "",
    }


# ---------------------------------------------------------------------------
# Request Context & Verified JWT `sub` Extraction
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RequestContext:
    """Normalized request context passed to every route handler."""

    sub: str
    route_key: str
    request_id: str
    path_params: dict[str, str]
    query: dict[str, str]
    body: dict[str, Any]

    @property
    def group_id(self) -> str:
        value = self.path_params.get("id", "")
        if not value:
            raise ApiError(400, "VALIDATION_ERROR", "Missing group id")
        return value


def extract_verified_sub(event: Mapping[str, Any]) -> str:
    """Extract verified caller `sub` strictly from JWT authorizer claims."""
    request_context = event.get("requestContext")
    if not isinstance(request_context, Mapping):
        raise ApiError(401, "UNAUTHORIZED", "Unauthorized")
    authorizer = request_context.get("authorizer")
    if not isinstance(authorizer, Mapping):
        raise ApiError(401, "UNAUTHORIZED", "Unauthorized")
    jwt_block = authorizer.get("jwt")
    if not isinstance(jwt_block, Mapping):
        raise ApiError(401, "UNAUTHORIZED", "Unauthorized")
    claims = jwt_block.get("claims")
    if not isinstance(claims, Mapping):
        raise ApiError(401, "UNAUTHORIZED", "Unauthorized")

    sub = claims.get("sub")
    if not isinstance(sub, str) or not sub.strip():
        raise ApiError(401, "UNAUTHORIZED", "Unauthorized")
    return sub.strip()


def _extract_request_id(event: Mapping[str, Any], context: Any) -> str:
    request_context = event.get("requestContext")
    if isinstance(request_context, Mapping):
        req_id = request_context.get("requestId")
        if isinstance(req_id, str) and req_id:
            return req_id
    aws_req_id = getattr(context, "aws_request_id", None)
    if isinstance(aws_req_id, str) and aws_req_id:
        return aws_req_id
    return "unknown"


def _extract_http_method(event: Mapping[str, Any]) -> str:
    request_context = event.get("requestContext")
    if isinstance(request_context, Mapping):
        http_info = request_context.get("http")
        if isinstance(http_info, Mapping):
            method = http_info.get("method")
            if isinstance(method, str) and method:
                return method.upper()
    method = event.get("httpMethod")
    if isinstance(method, str) and method:
        return method.upper()
    route_key = event.get("routeKey")
    if isinstance(route_key, str) and " " in route_key:
        return route_key.split(" ", 1)[0].upper()
    return ""


def _extract_origin(event: Mapping[str, Any]) -> str | None:
    headers = event.get("headers")
    if not isinstance(headers, Mapping):
        return None
    for key, value in headers.items():
        if isinstance(key, str) and key.lower() == "origin" and isinstance(value, str):
            return value
    return None


def _parse_body(event: Mapping[str, Any]) -> dict[str, Any]:
    raw_body = event.get("body")
    if raw_body is None:
        return {}
    if isinstance(raw_body, dict):
        return dict(raw_body)
    if not isinstance(raw_body, str):
        raise ApiError(400, "VALIDATION_ERROR", "Request body must be a JSON object")

    if event.get("isBase64Encoded"):
        try:
            raw_body = base64.b64decode(raw_body).decode("utf-8")
        except Exception as exc:
            raise ApiError(400, "VALIDATION_ERROR", "Invalid base64 request body") from exc

    if not raw_body.strip():
        return {}

    try:
        parsed = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise ApiError(400, "VALIDATION_ERROR", "Request body must be valid JSON") from exc

    if not isinstance(parsed, dict):
        raise ApiError(400, "VALIDATION_ERROR", "Request body must be a JSON object")
    return parsed


def _coerce_str_map(raw: Any) -> dict[str, str]:
    if not isinstance(raw, Mapping):
        return {}
    return {
        str(k): str(v)
        for k, v in raw.items()
        if k is not None and v is not None
    }


def build_request_context(event: Mapping[str, Any], context: Any = None) -> RequestContext:
    """Build a verified RequestContext from an API Gateway HTTP API v2 event."""
    sub = extract_verified_sub(event)
    route_key = event.get("routeKey")
    route_key_str = route_key if isinstance(route_key, str) else ""
    request_id = _extract_request_id(event, context)
    path_params = _coerce_str_map(event.get("pathParameters"))
    query = _coerce_str_map(event.get("queryStringParameters"))
    body = _parse_body(event)
    return RequestContext(
        sub=sub,
        route_key=route_key_str,
        request_id=request_id,
        path_params=path_params,
        query=query,
        body=body,
    )


# ---------------------------------------------------------------------------
# Logging & Entry Point
# ---------------------------------------------------------------------------


def _log_event(
    *,
    request_id: str,
    route_key: str,
    status: int,
    duration_ms: int,
    error_code: str | None = None,
) -> None:
    record: dict[str, Any] = {
        "requestId": request_id,
        "routeKey": route_key,
        "status": status,
        "durationMs": duration_ms,
    }
    if error_code is not None:
        record["errorCode"] = error_code
    _logger.info(_json_dumps(record))


def lambda_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    """AWS Lambda HTTP API v2 entry point."""
    started = time.monotonic()
    safe_event: Mapping[str, Any] = event if isinstance(event, Mapping) else {}
    request_id = _extract_request_id(safe_event, context)
    raw_route_key = safe_event.get("routeKey")
    route_key = raw_route_key if isinstance(raw_route_key, str) and raw_route_key else "UNKNOWN"
    method = _extract_http_method(safe_event)

    status = 500
    error_code: str | None = None

    try:
        if method == "OPTIONS":
            status = 204
            return preflight_response(_extract_origin(safe_event))

        ctx = build_request_context(safe_event, context)
        handler = resolve_handler(ctx.route_key)
        response = handler(ctx)
        status = int(response.get("statusCode", 200))
        return response
    except ApiError as exc:
        status = exc.status
        error_code = exc.code
        return error_response(exc, request_id)
    except Exception:
        status = 500
        error_code = "INTERNAL_ERROR"
        return error_response(
            ApiError(500, "INTERNAL_ERROR", "An internal error occurred"),
            request_id,
        )
    finally:
        duration_ms = int(round((time.monotonic() - started) * 1000))
        _log_event(
            request_id=request_id,
            route_key=route_key,
            status=status,
            duration_ms=duration_ms,
            error_code=error_code,
        )
