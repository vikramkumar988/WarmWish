"""Lambda proxy success and error envelopes."""

import json

from services.errors import ApiError

_JSON_HEADERS = {"Content-Type": "application/json"}


def ok(data: dict, status: int = 200) -> dict:
    """Success envelope: HTTP response whose body is `{"data": ...}`."""
    return {
        "statusCode": status,
        "headers": dict(_JSON_HEADERS),
        "body": json.dumps({"data": data}, allow_nan=False),
    }


def error_response(error: ApiError, request_id: str) -> dict:
    """Error envelope from INTERFACES.md §1. Never includes a stack trace."""
    payload: dict = {
        "code": error.code,
        "message": error.message,
        "requestId": _safe_request_id(request_id),
    }
    if error.details:
        payload["details"] = error.details
    return {
        "statusCode": error.status,
        "headers": dict(_JSON_HEADERS),
        "body": json.dumps({"error": payload}, allow_nan=False),
    }


def _safe_request_id(request_id: str) -> str:
    text = request_id if isinstance(request_id, str) else ""
    text = text.replace("\r", "").replace("\n", "")
    return text[:200] or "unknown"
