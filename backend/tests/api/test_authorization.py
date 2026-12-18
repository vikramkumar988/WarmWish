"""P2-03: D-48 order. The subject is the JWT sub, never body, query, or path."""

import pytest

from services.authorization import GroupAccess, load_group_access
from services.context import build_context
from services.database import put_item
from services.errors import ApiError
from tests.conftest import ORGANIZER_SUB, make_event, make_group, make_member

GROUP_ID = "9f3a1c2b7d4e8a10"


def _ctx(sub, body=None, query=None, path_extra=None):
    path = {"id": GROUP_ID}
    if path_extra:
        path.update(path_extra)
    event = make_event(
        "PUT /groups/{id}/settings",
        sub,
        path_params=path,
        body=body if body is not None else {},
        query=query,
    )
    return build_context(event)


def test_active_member_and_organizer(aws_tables):
    put_item("groups", make_group())
    put_item("members", make_member())
    access = load_group_access(_ctx(ORGANIZER_SUB), organizer_only=True, allowed_statuses={"OPEN"})
    assert isinstance(access, GroupAccess)
    assert access.is_organizer is True
    assert access.member["userSub"] == ORGANIZER_SUB
    assert access.group["status"] == "OPEN"


def test_identity_ignores_forged_sub_in_body_query_and_path(aws_tables):
    put_item("groups", make_group())
    put_item("members", make_member(user_sub="member-b", displayName="Bea"))
    put_item("members", make_member(user_sub=ORGANIZER_SUB))
    ctx = _ctx(
        "member-b",
        body={"sub": ORGANIZER_SUB, "userSub": ORGANIZER_SUB},
        query={"sub": ORGANIZER_SUB},
        path_extra={"sub": ORGANIZER_SUB, "userSub": ORGANIZER_SUB},
    )
    with pytest.raises(ApiError) as caught:
        load_group_access(ctx, organizer_only=True, allowed_statuses={"OPEN"})
    assert caught.value.status == 403
    assert caught.value.code == "FORBIDDEN"
    assert ORGANIZER_SUB not in caught.value.message


def test_missing_group_missing_member_and_withdrawn_are_404(aws_tables):
    with pytest.raises(ApiError) as missing_group:
        load_group_access(_ctx("member-b"), allowed_statuses={"OPEN"})
    assert missing_group.value.status == 404
    assert missing_group.value.code == "NOT_FOUND"

    put_item("groups", make_group(status="DRAWN"))
    with pytest.raises(ApiError) as missing_member:
        load_group_access(_ctx("stranger"), organizer_only=True, allowed_statuses={"OPEN"})
    assert missing_member.value.status == 404

    put_item("members", make_member(user_sub="member-w", memberStatus="WITHDRAWN"))
    with pytest.raises(ApiError) as withdrawn:
        load_group_access(_ctx("member-w"), organizer_only=True, allowed_statuses={"DRAWN"})
    assert withdrawn.value.status == 404
    assert withdrawn.value.message == missing_group.value.message


def test_status_codes_follow_authorization_order(aws_tables):
    put_item("groups", make_group(status="DRAWN"))
    put_item("members", make_member(user_sub="member-b", displayName="Bea"))
    with pytest.raises(ApiError) as forbidden:
        load_group_access(_ctx("member-b"), organizer_only=True, allowed_statuses={"OPEN"})
    assert forbidden.value.status == 403

    put_item("members", make_member())
    with pytest.raises(ApiError) as not_open:
        load_group_access(_ctx(ORGANIZER_SUB), organizer_only=True, allowed_statuses={"OPEN"})
    assert not_open.value.status == 409
    assert not_open.value.code == "GROUP_NOT_OPEN"

    with pytest.raises(ApiError) as other_state:
        load_group_access(_ctx(ORGANIZER_SUB), allowed_statuses={"REVEALING", "COMPLETED"})
    assert other_state.value.code == "INVALID_GROUP_STATE"


def test_any_status_when_filter_omitted(aws_tables):
    put_item("groups", make_group(status="COMPLETED"))
    put_item("members", make_member())
    access = load_group_access(_ctx(ORGANIZER_SUB))
    assert access.group["status"] == "COMPLETED"
    assert access.is_organizer is True
