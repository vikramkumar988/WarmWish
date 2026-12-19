"""Member wishlist handler (P2-09)."""

from __future__ import annotations

from typing import Any

from services import database
from services.authorization import load_group_access
from services.constants import (
    GROUP_STATUS_COMPLETED,
    GROUP_STATUSES,
    MEMBER_STATUS_ACTIVE,
    WISHLIST_ITEM_MAX,
    WISHLIST_ITEM_MIN,
    WISHLIST_MAX_ITEMS,
)
from services.context import RequestContext
from services.errors import ApiError
from services.responses import ok
from services.validation import reject_unknown_keys, require_list_of_text

_ALLOWED_WISHLIST_STATUSES = GROUP_STATUSES - {GROUP_STATUS_COMPLETED}
_WISHLIST_FIELDS = frozenset({"items"})


def put_wishlist(ctx: RequestContext) -> dict[str, Any]:
    """PUT /groups/{id}/wishlist — replace the caller's wishlist unless COMPLETED."""
    access = load_group_access(ctx, allowed_statuses=_ALLOWED_WISHLIST_STATUSES)
    reject_unknown_keys(ctx.body, _WISHLIST_FIELDS)

    items = require_list_of_text(
        ctx.body.get("items"),
        max_items=WISHLIST_MAX_ITEMS,
        item_min=WISHLIST_ITEM_MIN,
        item_max=WISHLIST_ITEM_MAX,
        field="items",
    )

    group_id = access.group["groupId"]
    caller_sub = access.member["userSub"]

    try:
        database.update_item(
            "members",
            {"groupId": group_id, "userSub": caller_sub},
            "SET wishlist = :items",
            condition="memberStatus = :active",
            values={":items": items, ":active": MEMBER_STATUS_ACTIVE},
        )
    except database.ConditionalCheckFailed as exc:
        raise ApiError(404, "NOT_FOUND", "Group not found") from exc

    return ok({"wishlist": items})
