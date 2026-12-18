"""Invite codes and hashes (D-01, D-46).

The plaintext code is returned to the caller once. Only the hash is stored.
"""

import hashlib
import hmac
import secrets

# Crockford base32 without I, L, O, U.
CROCKFORD_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
INVITE_CODE_LENGTH = 10

# Used when the group row is missing so the compare does the same work (D-46).
_DUMMY_HASH = hashlib.sha256(b"warmwish-missing-invite").hexdigest()


def generate_invite_code(length: int = INVITE_CODE_LENGTH) -> str:
    """Return a Crockford-base32 code. Default length is 10 (~50 bits)."""
    return "".join(secrets.choice(CROCKFORD_ALPHABET) for _ in range(length))


def build_invite_token(group_id: str, code: str) -> str:
    """`<groupId>.<CODE>` token shown once at create or rotate."""
    return f"{group_id}.{code}"


def hash_invite_code(group_id: str, code: str) -> str:
    """`sha256(groupId + ':' + CODE)` as hex. This is what DynamoDB stores."""
    return hashlib.sha256(f"{group_id}:{code}".encode("utf-8")).hexdigest()


def verify_invite_code(group_id: str, code: str, stored_hash: str | None) -> bool:
    """Constant-time check. A missing hash is compared against a dummy, then rejected.

    Callers must still return the same `INVALID_INVITE` response for every failure.
    """
    material = code if isinstance(code, str) else ""
    digest = hash_invite_code(group_id, material)
    expected = stored_hash if isinstance(stored_hash, str) and len(stored_hash) == len(digest) else _DUMMY_HASH
    matched = hmac.compare_digest(digest, expected)
    return bool(stored_hash) and matched
