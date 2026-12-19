"""Unit tests for rescue tasks and group completion lifecycle handlers (P4-08)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from handlers import lifecycle as lifecycle_handler
from services import database
from services.constants import (
    GROUP_STATUS_COMPLETED,
    GROUP_STATUS_DRAWN,
    GROUP_STATUS_OPEN,
    GROUP_STATUS_REVEALING,
)
from services.context import build_context
from services.errors import ApiError
from tests.conftest import ORGANIZER_SUB, make_event, make_group, make_member

GROUP_ID = "9f3a1c2b7d4e8a10"


def _ctx(route_key: str, sub: str, path_params: dict[str, str] | None = None):
    params = {"id": GROUP_ID}
    if path_params:
        params.update(path_params)
    return build_context(make_event(route_key, sub=sub, path_params=params))


def _data(resp: dict[str, Any]) -> dict[str, Any]:
    return json.loads(resp["body"])["data"]


def test_list_and_resolve_rescue_tasks_permissions_and_idempotency(aws_tables):
    tasks = [
        {
            "taskId": "t_abc123",
            "type": "ORPHANED_RECIPIENT",
            "recipientDisplayName": "Meera",
            "status": "OPEN",
            "createdAt": "2026-12-19T10:00:00Z",
            "resolvedAt": None,
        }
    ]
    make_group(
        group_id=GROUP_ID,
        status=GROUP_STATUS_REVEALING,
        rescue_tasks=tasks,
        put_item=True,
    )
    make_member(group_id=GROUP_ID, user_sub=ORGANIZER_SUB, display_name="Org", put_item=True)
    make_member(group_id=GROUP_ID, user_sub="u1", display_name="Meera", put_item=True)

    # Non-organizer blocked with 403, outsider with 404.
    with pytest.raises(ApiError) as exc_list_mem:
        lifecycle_handler.list_rescue_tasks(_ctx("GET /groups/{id}/rescue-tasks", "u1"))
    assert exc_list_mem.value.status == 403

    with pytest.raises(ApiError) as exc_list_out:
        lifecycle_handler.list_rescue_tasks(_ctx("GET /groups/{id}/rescue-tasks", "outsider"))
    assert exc_list_out.value.status == 404

    with pytest.raises(ApiError) as exc_res_mem:
        lifecycle_handler.resolve_rescue_task(
            _ctx("POST /groups/{id}/rescue-tasks/{taskId}/resolve", "u1", {"taskId": "t_abc123"})
        )
    assert exc_res_mem.value.status == 403

    # Organizer lists tasks.
    listed = _data(lifecycle_handler.list_rescue_tasks(_ctx("GET /groups/{id}/rescue-tasks", ORGANIZER_SUB)))
    assert listed == {"tasks": tasks}

    # Unknown task -> 404.
    with pytest.raises(ApiError) as exc_unknown:
        lifecycle_handler.resolve_rescue_task(
            _ctx(
                "POST /groups/{id}/rescue-tasks/{taskId}/resolve",
                ORGANIZER_SUB,
                {"taskId": "t_missing"},
            )
        )
    assert exc_unknown.value.status == 404

    # Resolve task -> RESOLVED with resolvedAt; second call is idempotent.
    res1 = _data(
        lifecycle_handler.resolve_rescue_task(
            _ctx(
                "POST /groups/{id}/rescue-tasks/{taskId}/resolve",
                ORGANIZER_SUB,
                {"taskId": "t_abc123"},
            )
        )
    )
    assert res1["task"]["status"] == "RESOLVED"
    assert isinstance(res1["task"]["resolvedAt"], str)

    res2 = _data(
        lifecycle_handler.resolve_rescue_task(
            _ctx(
                "POST /groups/{id}/rescue-tasks/{taskId}/resolve",
                ORGANIZER_SUB,
                {"taskId": "t_abc123"},
            )
        )
    )
    assert res2 == res1


@pytest.mark.parametrize("bad_status", [GROUP_STATUS_OPEN, GROUP_STATUS_DRAWN, GROUP_STATUS_COMPLETED])
def test_complete_group_requires_revealing_and_organizer(aws_tables, bad_status):
    make_group(group_id=GROUP_ID, status=bad_status, put_item=True)
    make_member(group_id=GROUP_ID, user_sub=ORGANIZER_SUB, put_item=True)
    make_member(group_id=GROUP_ID, user_sub="u1", put_item=True)

    with pytest.raises(ApiError) as exc_mem:
        lifecycle_handler.complete_group(_ctx("POST /groups/{id}/complete", "u1"))
    assert exc_mem.value.status == 403

    with pytest.raises(ApiError) as exc_state:
        lifecycle_handler.complete_group(_ctx("POST /groups/{id}/complete", ORGANIZER_SUB))
    assert exc_state.value.status == 409
    assert exc_state.value.code == "INVALID_GROUP_STATE"


def test_complete_group_transitions_revealing_to_completed(aws_tables):
    make_group(group_id=GROUP_ID, status=GROUP_STATUS_REVEALING, put_item=True)
    make_member(group_id=GROUP_ID, user_sub=ORGANIZER_SUB, put_item=True)

    resp = lifecycle_handler.complete_group(_ctx("POST /groups/{id}/complete", ORGANIZER_SUB))
    assert resp["statusCode"] == 200
    assert _data(resp) == {"status": GROUP_STATUS_COMPLETED}
    assert database.get_group(GROUP_ID, consistent=True)["status"] == GROUP_STATUS_COMPLETED
