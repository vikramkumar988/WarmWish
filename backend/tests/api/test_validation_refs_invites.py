"""P2-02: validation, member refs, and invite helpers."""

import hashlib
import json

import pytest

from services.constants import (
    KINDNESS_CHALLENGE_IDS,
    MAX_PARTICIPANTS,
    MIN_PARTICIPANTS,
)
from services.errors import ApiError
from services.invites import (
    CROCKFORD_ALPHABET,
    build_invite_token,
    generate_invite_code,
    hash_invite_code,
    verify_invite_code,
)
from services.refs import member_ref
from services.validation import clean_text, reject_unknown_keys, require_int, require_list_of_text


def test_limits_and_kindness_catalog():
    assert MIN_PARTICIPANTS == 3
    assert MAX_PARTICIPANTS == 40
    assert KINDNESS_CHALLENGE_IDS == {f"kc-{number:02d}" for number in range(1, 9)}


def test_clean_text_normalises_and_strips_controls():
    assert clean_text("  cafe\u0301\u0000  ", 1, 10, "displayName") == "caf\u00e9"


def test_clean_text_does_not_echo_the_rejected_value():
    secret = "super-secret-wishlist-value"
    with pytest.raises(ApiError) as caught:
        clean_text(secret, 1, 8, "wishlist")
    assert caught.value.code == "VALIDATION_ERROR"
    assert secret not in json.dumps(caught.value.details)
    assert secret not in caught.value.message
    assert caught.value.details == {"wishlist": "too long"}


def test_require_int_rejects_bools_and_bounds():
    assert require_int(300, "budgetMin", min=0, max=100000) == 300
    with pytest.raises(ApiError) as caught:
        require_int(True, "budgetMin", min=0, max=100000)
    assert caught.value.details == {"budgetMin": "must be an integer"}
    with pytest.raises(ApiError) as too_big:
        require_int(100001, "budgetMax", min=0, max=100000)
    assert too_big.value.details == {"budgetMax": "too large"}


def test_require_list_and_unknown_keys_hide_values():
    assert require_list_of_text([" books "], "items", max_items=20, item_min=1, item_max=80) == ["books"]
    with pytest.raises(ApiError) as caught:
        reject_unknown_keys({"groupName": "secret-name", "userSub": "forged-sub"}, {"groupName"})
    assert caught.value.details == {"userSub": "unknown"}
    assert "secret-name" not in json.dumps(caught.value.details)
    assert "forged-sub" not in json.dumps(caught.value.details)


def test_member_ref_is_stable_16_hex_chars():
    expected = hashlib.sha256(b"g1:user-1:ref").hexdigest()[:16]
    assert member_ref("g1", "user-1") == expected
    assert member_ref("g1", "user-1") == member_ref("g1", "user-1")
    assert member_ref("g1", "user-2") != expected
    assert len(member_ref("g1", "user-1")) == 16


def test_invite_generate_hash_and_verify():
    code = generate_invite_code()
    assert len(code) == 10
    assert set(code) <= set(CROCKFORD_ALPHABET)
    assert set("ILOU").isdisjoint(CROCKFORD_ALPHABET)
    token = build_invite_token("group1", code)
    assert token == f"group1.{code}"
    stored = hash_invite_code("group1", code)
    assert stored == hashlib.sha256(f"group1:{code}".encode()).hexdigest()
    assert verify_invite_code("group1", code, stored) is True
    assert verify_invite_code("group1", "WRONGCODE1", stored) is False
    assert verify_invite_code("group1", code, None) is False
    assert verify_invite_code("missing", code, None) is False
