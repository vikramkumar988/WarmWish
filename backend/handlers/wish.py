"""Winter Warmth wish and pledge handlers (P2-11)."""

from __future__ import annotations

from typing import Any

from services import database, refs
from services.authorization import load_group_access
from services.constants import (
    GROUP_STATUS_COMPLETED,
    GROUP_STATUSES,
    MEMBER_STATUS_ACTIVE,
    WISH_STATUS_OPEN,
    WISH_STATUS_PLEDGED,
    WISH_TEXT_MAX,
    WISH_TEXT_MIN,
)
from services.context import RequestContext
from services.errors import ApiError
from services.responses import ok
from services.validation import clean_text

_ALLOWED_WRITE_STATUSES = GROUP_STATUSES - {GROUP_STATUS_COMPLETED}


def _set_or_clear_own_wish(group_id: str, caller_sub: str, raw_text: Any) -> dict[str, Any]:
    if raw_text is None:
        wish_value: dict[str, Any] | None = None
    else:
        text = clean_text(raw_text, WISH_TEXT_MIN, WISH_TEXT_MAX, "text")
        wish_value = {
            "text": text,
            "status": WISH_STATUS_OPEN,
            "createdAt": database.now_iso(),
        }

    try:
        database.update_item(
            "members",
            {"groupId": group_id, "userSub": caller_sub},
            "SET winterWish = :wish",
            condition=(
                "memberStatus = :active AND "
                "(attribute_not_exists(winterWish) OR winterWish = :null "
                "OR winterWish.#wstatus = :open)"
            ),
            names={"#wstatus": "status"},
            values={
                ":wish": wish_value,
                ":active": MEMBER_STATUS_ACTIVE,
                ":null": None,
                ":open": WISH_STATUS_OPEN,
            },
        )
    except database.ConditionalCheckFailed as exc:
        fresh = database.get_member(group_id, caller_sub, consistent=True)
        if fresh is None or fresh.get("memberStatus") != MEMBER_STATUS_ACTIVE:
            raise ApiError(404, "NOT_FOUND", "Group not found") from exc
        if isinstance(fresh.get("winterWish"), dict) and fresh["winterWish"].get("status") == WISH_STATUS_PLEDGED:
            raise ApiError(
                409,
                "WISH_ALREADY_PLEDGED",
                "Cannot edit or clear a wish that has already been pledged",
            ) from exc
        raise

    return ok({"winterWish": wish_value})


def _pledge_or_unpledge(
    group_id: str,
    caller_sub: str,
    raw_ref: Any,
    pledge: Any,
) -> dict[str, Any]:
    target_ref = clean_text(raw_ref, 1, 64, "memberRef")
    if not isinstance(pledge, bool):
        raise ApiError(
            400,
            "VALIDATION_ERROR",
            "Invalid pledge",
            details={"pledge": "must be a boolean"},
        )

    if target_ref == refs.member_ref(group_id, caller_sub):
        raise ApiError(400, "CANNOT_PLEDGE_OWN_WISH", "You cannot pledge your own wish")

    members = database.list_members(group_id, consistent=True)
    target_member = next(
        (
            m
            for m in members
            if m.get("memberStatus") == MEMBER_STATUS_ACTIVE
            and refs.member_ref(group_id, m["userSub"]) == target_ref
        ),
        None,
    )
    if target_member is None or not isinstance(target_member.get("winterWish"), dict):
        raise ApiError(404, "NOT_FOUND", "Member wish not found")

    target_sub = target_member["userSub"]

    if pledge:
        try:
            database.update_item(
                "members",
                {"groupId": group_id, "userSub": target_sub},
                "SET winterWish.#wstatus = :pledged, winterWish.pledgedBySub = :caller",
                condition=(
                    "memberStatus = :active AND attribute_exists(winterWish) "
                    "AND winterWish <> :null AND winterWish.#wstatus = :open"
                ),
                names={"#wstatus": "status"},
                values={
                    ":pledged": WISH_STATUS_PLEDGED,
                    ":caller": caller_sub,
                    ":active": MEMBER_STATUS_ACTIVE,
                    ":null": None,
                    ":open": WISH_STATUS_OPEN,
                },
            )
        except database.ConditionalCheckFailed as exc:
            fresh = database.get_member(group_id, target_sub, consistent=True)
            if (
                fresh is None
                or fresh.get("memberStatus") != MEMBER_STATUS_ACTIVE
                or not isinstance(fresh.get("winterWish"), dict)
            ):
                raise ApiError(404, "NOT_FOUND", "Member wish not found") from exc
            raise ApiError(409, "WISH_ALREADY_PLEDGED", "This wish has already been pledged") from exc

        return ok({"memberRef": target_ref, "status": WISH_STATUS_PLEDGED, "pledgedByMe": True})

    try:
        database.update_item(
            "members",
            {"groupId": group_id, "userSub": target_sub},
            "SET winterWish.#wstatus = :open REMOVE winterWish.pledgedBySub",
            condition=(
                "memberStatus = :active AND attribute_exists(winterWish) "
                "AND winterWish <> :null AND winterWish.#wstatus = :pledged "
                "AND winterWish.pledgedBySub = :caller"
            ),
            names={"#wstatus": "status"},
            values={
                ":open": WISH_STATUS_OPEN,
                ":pledged": WISH_STATUS_PLEDGED,
                ":caller": caller_sub,
                ":active": MEMBER_STATUS_ACTIVE,
                ":null": None,
            },
        )
    except database.ConditionalCheckFailed as exc:
        fresh = database.get_member(group_id, target_sub, consistent=True)
        if (
            fresh is None
            or fresh.get("memberStatus") != MEMBER_STATUS_ACTIVE
            or not isinstance(fresh.get("winterWish"), dict)
        ):
            raise ApiError(404, "NOT_FOUND", "Member wish not found") from exc
        raise ApiError(
            409,
            "PLEDGE_NOT_YOURS",
            "Only the member who pledged this wish can unpledge it",
        ) from exc

    return ok({"memberRef": target_ref, "status": WISH_STATUS_OPEN, "pledgedByMe": False})


def put_wish(ctx: RequestContext) -> dict[str, Any]:
    """PUT /groups/{id}/wish — set/clear own wish or pledge/unpledge another member's wish."""
    access = load_group_access(ctx, allowed_statuses=_ALLOWED_WRITE_STATUSES)
    group_id = access.group["groupId"]
    caller_sub = access.member["userSub"]

    keys = set(ctx.body.keys())
    if keys == {"text"}:
        return _set_or_clear_own_wish(group_id, caller_sub, ctx.body["text"])
    if keys == {"memberRef", "pledge"}:
        return _pledge_or_unpledge(
            group_id, caller_sub, ctx.body["memberRef"], ctx.body["pledge"]
        )

    raise ApiError(
        400,
        "VALIDATION_ERROR",
        "Request body must contain either {text} or {memberRef, pledge}",
        details={"body": "invalid field combination"},
    )


def get_wishes(ctx: RequestContext) -> dict[str, Any]:
    """GET /groups/{id}/wishes — return other ACTIVE members' wishes without pledger identity."""
    access = load_group_access(ctx)
    group_id = access.group["groupId"]
    caller_sub = access.member["userSub"]

    members = database.list_members(group_id)
    other_with_wishes = [
        m
        for m in members
        if m.get("memberStatus") == MEMBER_STATUS_ACTIVE
        and m["userSub"] != caller_sub
        and isinstance(m.get("winterWish"), dict)
    ]
    other_with_wishes.sort(
        key=lambda m: (
            m["winterWish"].get("createdAt", ""),
            refs.member_ref(group_id, m["userSub"]),
        )
    )

    wishes = [
        {
            "memberRef": refs.member_ref(group_id, m["userSub"]),
            "displayName": m["displayName"],
            "text": m["winterWish"]["text"],
            "status": m["winterWish"]["status"],
            "pledgedByMe": m["winterWish"].get("pledgedBySub") == caller_sub,
        }
        for m in other_with_wishes
    ]
    return ok({"wishes": wishes})
