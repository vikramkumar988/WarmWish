"""Structured, privacy-safe JSON logging (D-35)."""

from __future__ import annotations

import json
import logging
import sys
from typing import Any

class _StdoutHandler(logging.Handler):
    """Emit log lines to the current sys.stdout so test captures always see them."""

    def emit(self, record: logging.LogRecord) -> None:
        sys.stdout.write(f"{self.format(record)}\n")
        sys.stdout.flush()


_logger = logging.getLogger("warmwish")
_logger.setLevel(logging.INFO)
_logger.propagate = False
if not any(isinstance(handler, _StdoutHandler) for handler in _logger.handlers):
    _handler = _StdoutHandler()
    _handler.setFormatter(logging.Formatter("%(message)s"))
    _logger.addHandler(_handler)

_ALLOWED_LOG_KEYS = frozenset({"requestId", "routeKey", "status", "durationMs", "errorCode"})


def log_event(
    *,
    request_id: str,
    route_key: str,
    status: int,
    duration_ms: int | float,
    error_code: str | None = None,
) -> None:
    """Emit one structured JSON log line containing only D-35-approved fields."""
    payload: dict[str, Any] = {
        "requestId": str(request_id),
        "routeKey": str(route_key),
        "status": int(status),
        "durationMs": int(round(duration_ms)),
    }
    if error_code is not None:
        payload["errorCode"] = str(error_code)

    line = json.dumps(payload, separators=(",", ":"), ensure_ascii=True)
    _logger.info(line)
