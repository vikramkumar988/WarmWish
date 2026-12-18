"""HTTP API payload v2 → RequestContext. Identity comes only from the JWT."""

import base64
import binascii
import json
from dataclasses import dataclass

from services.errors import ApiError


@dataclass(frozen=True)
class RequestContext:
    sub: str
    route_key: str
    request_id: str
    path_params: dict[str, str]
    query: dict[str, str]
    body: dict

    @property
    def group_id(self) -> str:
        """Path parameter `id` only. Never a body, query, or other path field."""
        group_id = self.path_params.get("id", "")
        if not group_id:
            raise ApiError(400, "VALIDATION_ERROR", "The request is invalid", details={"id": "required"})
        return group_id


def jwt_sub(event: dict) -> str:
    """Return `requestContext.authorizer.jwt.claims.sub`, or raise 401.

    There is no fallback to the body, query string, path, or any other claim.
    """
    claims = _jwt_claims(event)
    sub = claims.get("sub") if isinstance(claims, dict) else None
    if not isinstance(sub, str) or not sub.strip() or sub != sub.strip():
        raise ApiError(401, "UNAUTHORIZED", "Unauthorized")
    return sub


def build_context(event: dict) -> RequestContext:
    """Build a context from an API Gateway HTTP API payload v2 event."""
    if not isinstance(event, dict):
        raise ApiError(400, "VALIDATION_ERROR", "The request is invalid", details={"body": "invalid"})
    return RequestContext(
        sub=jwt_sub(event),
        route_key=_route_key(event),
        request_id=_request_id(event),
        path_params=_string_map(event.get("pathParameters")),
        query=_string_map(event.get("queryStringParameters")),
        body=_parse_body(event),
    )


def _jwt_claims(event: dict) -> dict:
    request_context = event.get("requestContext")
    if not isinstance(request_context, dict):
        return {}
    authorizer = request_context.get("authorizer")
    if not isinstance(authorizer, dict):
        return {}
    jwt = authorizer.get("jwt")
    if not isinstance(jwt, dict):
        return {}
    claims = jwt.get("claims")
    return claims if isinstance(claims, dict) else {}


def _route_key(event: dict) -> str:
    route_key = event.get("routeKey")
    if not isinstance(route_key, str):
        return ""
    return route_key


def _request_id(event: dict) -> str:
    request_context = event.get("requestContext")
    if isinstance(request_context, dict):
        request_id = request_context.get("requestId")
        if isinstance(request_id, str) and request_id.strip():
            return request_id.strip()
    return "unknown"


def _string_map(value) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    mapped: dict[str, str] = {}
    for key, item in value.items():
        if isinstance(key, str) and isinstance(item, str):
            mapped[key] = item
    return mapped


def _parse_body(event: dict) -> dict:
    raw = event.get("body")
    if raw is None or raw == "":
        return {}
    if not isinstance(raw, str):
        raise ApiError(400, "VALIDATION_ERROR", "The request is invalid", details={"body": "invalid"})
    if event.get("isBase64Encoded") is True:
        try:
            raw = base64.b64decode(raw, validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError):
            raise ApiError(400, "VALIDATION_ERROR", "The request is invalid", details={"body": "invalid"}) from None
    if raw == "":
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        raise ApiError(400, "VALIDATION_ERROR", "The request is invalid", details={"body": "invalid"}) from None
    if parsed is None:
        return {}
    if not isinstance(parsed, dict):
        raise ApiError(400, "VALIDATION_ERROR", "The request is invalid", details={"body": "must be an object"})
    return parsed
