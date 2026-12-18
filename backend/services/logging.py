"""The only logging path (D-35). One JSON line, five fields, nothing else."""

import json
import sys

_MAX_TOKEN = 200


def log_event(*, request_id, route_key, status, duration_ms, error_code=None) -> None:
    """Write one structured log line.

    Accepted fields are only request id, route key, status, duration, and an
    optional error code. Bodies, wishlists, exclusions, invite codes, tokens,
    and assignments cannot be passed through this signature.
    """
    payload = {
        "requestId": _token(request_id),
        "routeKey": _token(route_key),
        "status": int(status),
        "durationMs": int(duration_ms),
    }
    if error_code is not None:
        payload["errorCode"] = _token(error_code)
    sys.stdout.write(json.dumps(payload, separators=(",", ":"), allow_nan=False) + "\n")


def _token(value) -> str:
    text = value if isinstance(value, str) else ""
    text = text.replace("\r", " ").replace("\n", " ")
    return text[:_MAX_TOKEN]
