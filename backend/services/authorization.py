"""Group authorization in one fixed order (D-48).

Identity is `ctx.sub` from the verified JWT. This module never reads a subject
from the body, query string, or path.
"""

from dataclasses import dataclass

from services.database import get_group, get_member
from services.errors import ApiError


@dataclass(frozen=True)
class GroupAccess:
    group: dict
    member: dict
    is_organizer: bool


def load_group_access(
    ctx,
    *,
    organizer_only: bool = False,
    allowed_statuses: set[str] | None = None,
    consistent: bool = False,
) -> GroupAccess:
    """Steps 2–5 of D-48. Step 1 (`sub`) is already on `ctx`.

    Order: group exists → caller is an ACTIVE member → organizer → status.
    Missing group, missing member, and withdrawn member all return 404 with the
    same message. Body validation stays in the handler, after this returns.
    """
    sub = ctx.sub
    if not isinstance(sub, str) or not sub:
        raise ApiError(401, "UNAUTHORIZED", "Unauthorized")
    group_id = ctx.group_id

    group = get_group(group_id, consistent=consistent)
    if group is None:
        raise ApiError(404, "NOT_FOUND", "Not found")

    member = get_member(group_id, sub, consistent=consistent)
    if member is None or member.get("memberStatus") != "ACTIVE":
        raise ApiError(404, "NOT_FOUND", "Not found")

    is_organizer = group.get("ownerSub") == sub
    if organizer_only and not is_organizer:
        raise ApiError(403, "FORBIDDEN", "Only the organizer can perform this action")

    if allowed_statuses is not None and group.get("status") not in allowed_statuses:
        if set(allowed_statuses) == {"OPEN"}:
            raise ApiError(409, "GROUP_NOT_OPEN", "This group is not open for that action")
        raise ApiError(409, "INVALID_GROUP_STATE", "The group state does not allow this action")

    return GroupAccess(group=group, member=member, is_organizer=is_organizer)
