"""Opaque member references (D-62)."""

import hashlib


def member_ref(group_id: str, sub: str) -> str:
    """Stable 16-hex-char id for a member inside one group. Not reversible to `sub`."""
    digest = hashlib.sha256(f"{group_id}:{sub}:ref".encode("utf-8")).hexdigest()
    return digest[:16]
