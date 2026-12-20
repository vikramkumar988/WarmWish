"""Group authorization and state-guard enforcement (D-32, D-48)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from services import database
from services.constants import GROUP_STATUS_OPEN, MEMBER_STATUS_ACTIVE

try:
    from services.errors import ApiError  # type: ignore[import-not-found]
except ImportError:
    try:
        from app import ApiError
    except ImportError:
        from backend.app import ApiError  # type: ignore[import-not-found]

try:
    from services.context import RequestContext  # type: ignore[import-not-found]
except ImportError:
    try:
        from app import RequestContext
    except ImportError:
        from backend.app import RequestContext  # type: ignore[import-not-found]


@dataclass(frozen=True)
class GroupAccess:
    """Verified group, active membership, and organizer flag for the caller."""

    group: dict[str, Any]
    member: dict[str, Any]
    is_organizer: bool


def require_authenticated_sub(ctx: RequestContext) -> str:
    """Step 1 (D-48): ensure caller identity comes from a non-empty verified JWT sub."""
    sub = getattr(ctx, "sub", None)
    if not isinstance(sub, str) or not sub.strip():
        raise ApiError(401, "UNAUTHORIZED", "Unauthorized")
    return sub.strip()


def require_group_status(
    group: dict[str, Any],
    allowed_statuses: Iterable[str],
    *,
    error_code: str | None = None,
) -> None:
    """Step 5 (D-48): enforce allowed group status, raising 409 on conflict."""
    allowed = set(allowed_statuses)
    status = group.get("status")
    if status in allowed:
        return

    if error_code is not None:
        code = error_code
    elif allowed == {GROUP_STATUS_OPEN}:
        code = "GROUP_NOT_OPEN"
    else:
        code = "INVALID_GROUP_STATE"

    message = (
        "Group is not open"
        if code == "GROUP_NOT_OPEN"
        else "Action is not allowed in the current group state"
    )
    raise ApiError(409, code, message)


def load_group_access(
    ctx: RequestContext,
    *,
    organizer_only: bool = False,
    allowed_statuses: set[str] | frozenset[str] | None = None,
    consistent: bool = False,
) -> GroupAccess:
    """Enforce D-48 steps 1-5 and return GroupAccess(group, member, is_organizer).

    Order:
      1. Authenticated `sub` (401 UNAUTHORIZED)
      2. Group exists (404 NOT_FOUND)
      3. Caller is an ACTIVE member (404 NOT_FOUND; missing or WITHDRAWN -> 404)
      4. Organizer role if `organizer_only=True` (403 FORBIDDEN)
      5. Group status in `allowed_statuses` (409 GROUP_NOT_OPEN or INVALID_GROUP_STATE)
    """
    sub = require_authenticated_sub(ctx)
    group_id = ctx.group_id

    group = database.get_group(group_id, consistent=consistent)
    if group is None or group.get("status") == "DELETING":
        raise ApiError(404, "NOT_FOUND", "Group not found")

    member = database.get_member(group_id, sub, consistent=consistent)
    if member is None or member.get("memberStatus") != MEMBER_STATUS_ACTIVE:
        raise ApiError(404, "NOT_FOUND", "Group not found")

    is_organizer = group.get("ownerSub") == sub
    if organizer_only and not is_organizer:
        raise ApiError(403, "FORBIDDEN", "Only the group organizer can perform this action")

    if allowed_statuses is not None:
        require_group_status(group, allowed_statuses)

    return GroupAccess(group=group, member=member, is_organizer=is_organizer)
