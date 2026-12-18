"""Opaque privacy-safe member reference helpers (D-62)."""

from __future__ import annotations

import hashlib


def member_ref(group_id: str, sub: str) -> str:
    """Return the deterministic 16-hex-char memberRef for a (group_id, sub) pair."""
    digest = hashlib.sha256(f"{group_id}:{sub}:ref".encode("utf-8")).hexdigest()
    return digest[:16]
