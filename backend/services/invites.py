"""Invite token generation, hashing, parsing, and constant-time verification (D-45, D-46)."""

from __future__ import annotations

import hashlib
import hmac
import secrets

from services.constants import CROCKFORD_BASE32_ALPHABET, INVITE_CODE_LENGTH

CROCKFORD_ALPHABET = CROCKFORD_BASE32_ALPHABET

try:
    from services.errors import ApiError  # type: ignore[import-not-found]
except ImportError:
    try:
        from app import ApiError
    except ImportError:
        from backend.app import ApiError  # type: ignore[import-not-found]

_DUMMY_INVITE_HASH = hashlib.sha256(b"warmwish:dummy-invite-code").hexdigest()


def generate_invite_code(length: int = INVITE_CODE_LENGTH) -> str:
    """Generate a cryptographically random Crockford-base32 invite code."""
    return "".join(secrets.choice(CROCKFORD_BASE32_ALPHABET) for _ in range(length))


def format_invite_token(group_id: str, invite_code: str) -> str:
    """Format an invite token as '<groupId>.<inviteCode>'."""
    return f"{group_id}.{invite_code}"


def parse_invite_token(token: str) -> tuple[str, str]:
    """Split '<groupId>.<inviteCode>' into (group_id, invite_code)."""
    if not isinstance(token, str) or token.count(".") != 1:
        raise ApiError(
            400,
            "VALIDATION_ERROR",
            "Invalid invite token",
            details={"inviteToken": "must be formatted as <groupId>.<inviteCode>"},
        )
    group_id, invite_code = token.split(".", 1)
    if not group_id.strip() or not invite_code.strip():
        raise ApiError(
            400,
            "VALIDATION_ERROR",
            "Invalid invite token",
            details={"inviteToken": "groupId and inviteCode must be non-empty"},
        )
    return group_id.strip(), invite_code.strip()


def hash_invite_code(group_id: str, invite_code: str) -> str:
    """Compute SHA-256 hex digest of '<groupId>:<inviteCode>'."""
    return hashlib.sha256(f"{group_id}:{invite_code}".encode("utf-8")).hexdigest()


def verify_invite_code(group_id: str, invite_code: str, expected_hash: str | None) -> bool:
    """Verify an invite code in constant time, equalizing work when group/hash is missing."""
    candidate = hash_invite_code(group_id, invite_code)
    target = (
        expected_hash
        if isinstance(expected_hash, str) and len(expected_hash) == len(_DUMMY_INVITE_HASH)
        else _DUMMY_INVITE_HASH
    )
    matches = hmac.compare_digest(candidate, target)
    return bool(expected_hash) and matches


def create_invite_credentials(group_id: str) -> tuple[str, str]:
    """Generate a new invite token and its SHA-256 storage hash: (inviteToken, inviteCodeHash)."""
    code = generate_invite_code()
    token = format_invite_token(group_id, code)
    code_hash = hash_invite_code(group_id, code)
    return token, code_hash


def build_invite_token(group_id: str, invite_code: str) -> str:
    """Return the canonical <groupId>.<CODE> invite token."""
    return format_invite_token(group_id, invite_code)
