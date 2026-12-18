"""Shared domain constants, validation limits, and enums for WarmWish."""

from __future__ import annotations

# Participant limits (D-05)
MIN_PARTICIPANTS = 3
MAX_PARTICIPANTS = 40

# Field validation limits (D-51)
GROUP_NAME_MIN = 3
GROUP_NAME_MAX = 60

DISPLAY_NAME_MIN = 1
DISPLAY_NAME_MAX = 40

BUDGET_MIN = 0
BUDGET_MAX = 100_000

WISHLIST_MAX_ITEMS = 20
WISHLIST_ITEM_MIN = 1
WISHLIST_ITEM_MAX = 80

EXCLUSIONS_MAX = 10

WISH_TEXT_MIN = 1
WISH_TEXT_MAX = 140

# Group status lifecycle (INTERFACES.md §10, §14)
GROUP_STATUS_OPEN = "OPEN"
GROUP_STATUS_DRAWN = "DRAWN"
GROUP_STATUS_REVEALING = "REVEALING"
GROUP_STATUS_COMPLETED = "COMPLETED"
GROUP_STATUSES: frozenset[str] = frozenset(
    {
        GROUP_STATUS_OPEN,
        GROUP_STATUS_DRAWN,
        GROUP_STATUS_REVEALING,
        GROUP_STATUS_COMPLETED,
    }
)

# Member status enum (INTERFACES.md §10)
MEMBER_STATUS_ACTIVE = "ACTIVE"
MEMBER_STATUS_WITHDRAWN = "WITHDRAWN"
MEMBER_STATUSES: frozenset[str] = frozenset(
    {
        MEMBER_STATUS_ACTIVE,
        MEMBER_STATUS_WITHDRAWN,
    }
)

# Winter wish status enum (INTERFACES.md §5, §8)
WISH_STATUS_OPEN = "OPEN"
WISH_STATUS_PLEDGED = "PLEDGED"
WISH_STATUSES: frozenset[str] = frozenset(
    {
        WISH_STATUS_OPEN,
        WISH_STATUS_PLEDGED,
    }
)

# Fixed Kindness challenge catalog (D-15, INTERFACES.md §9)
KINDNESS_CHALLENGES: dict[str, str] = {
    "kc-01": "Send a warm message to someone far from home",
    "kc-02": "Write a handwritten winter card",
    "kc-03": "Check in on someone who lives alone",
    "kc-04": "Donate a warm item (blanket, sweater, socks)",
    "kc-05": "Share a hot drink with someone",
    "kc-06": "Give a sincere compliment",
    "kc-07": "Help a neighbour or stranger with something small",
    "kc-08": "Thank someone who made your winter easier",
}
KINDNESS_CHALLENGE_IDS: frozenset[str] = frozenset(KINDNESS_CHALLENGES.keys())

# Invite code generation (Crockford base32 without I, L, O, U)
INVITE_CODE_LENGTH = 10
CROCKFORD_BASE32_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
