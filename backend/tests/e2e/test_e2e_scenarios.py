"""End-to-end lifecycle scenarios for WarmWish (P4-11).

Runs all 6 scenarios from docs/parts/part-4-algorithm-draw-qa.md §9.
- Default (offline / CI): executes full HTTP-event routing through app.lambda_handler against moto.
- Live dev stack (WARMWISH_E2E_LIVE=1): obtains Cognito ID tokens via admin_initiate_auth
  and calls the deployed API Gateway endpoint.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

import boto3
import pytest

import app
from tests.conftest import make_event

_LIVE_MODE = os.environ.get("WARMWISH_E2E_LIVE", "").strip() == "1"


@dataclass
class ApiResponse:
    status: int
    body: dict[str, Any]

    @property
    def data(self) -> dict[str, Any]:
        return self.body["data"]

    @property
    def error(self) -> dict[str, Any]:
        return self.body["error"]


class E2EClient:
    """Unified API client supporting both in-process Lambda/moto and live API Gateway."""

    def __init__(self, tokens: dict[str, str] | None = None, api_url: str | None = None):
        self._tokens = tokens or {}
        self._api_url = (api_url or "").rstrip("/")

    def call(
        self,
        user_key: str,
        method: str,
        path: str,
        *,
        route_key: str | None = None,
        path_params: dict[str, str] | None = None,
        body: dict[str, Any] | None = None,
    ) -> ApiResponse:
        if _LIVE_MODE:
            url = f"{self._api_url}{path}"
            headers = {"Authorization": f"Bearer {self._tokens[user_key]}"}
            payload = None
            if body is not None:
                payload = json.dumps(body).encode("utf-8")
                headers["Content-Type"] = "application/json"
            req = urllib.request.Request(url, data=payload, headers=headers, method=method)
            try:
                with urllib.request.urlopen(req, timeout=15) as resp:
                    return ApiResponse(resp.status, json.loads(resp.read().decode("utf-8")))
            except urllib.error.HTTPError as err:
                return ApiResponse(err.code, json.loads(err.read().decode("utf-8")))

        rk = route_key or f"{method} {path}"
        event = make_event(rk, sub=user_key, path_params=path_params or {}, body=body)
        resp = app.lambda_handler(event, None)
        return ApiResponse(resp["statusCode"], json.loads(resp["body"]))


def _load_live_tokens() -> tuple[dict[str, str], str]:
    api_url = os.environ["WARMWISH_API_URL"]
    client_id = os.environ["WARMWISH_COGNITO_CLIENT_ID"]
    region = os.environ.get("AWS_REGION", "ap-south-1")
    users = json.loads(os.environ["WARMWISH_E2E_USERS_JSON"])
    cognito = boto3.client("cognito-idp", region_name=region)
    tokens: dict[str, str] = {}
    for key, creds in users.items():
        auth = cognito.admin_initiate_auth(
            UserPoolId=os.environ["WARMWISH_COGNITO_USER_POOL_ID"],
            ClientId=client_id,
            AuthFlow="ADMIN_USER_PASSWORD_AUTH",
            AuthParameters={
                "USERNAME": creds["username"],
                "PASSWORD": creds["password"],
            },
        )
        tokens[key] = auth["AuthenticationResult"]["IdToken"]
    return tokens, api_url


@pytest.fixture
def e2e_client(request: pytest.FixtureRequest) -> E2EClient:
    if _LIVE_MODE:
        tokens, api_url = _load_live_tokens()
        return E2EClient(tokens=tokens, api_url=api_url)
    request.getfixturevalue("aws_tables")
    return E2EClient()


def _create_and_join(
    client: E2EClient,
    user_keys: list[str],
    *,
    group_name: str = "Winter E2E Exchange",
) -> tuple[str, dict[str, str]]:
    """Create a group with user_keys[0] as organizer, join the rest, return (groupId, {key: memberRef})."""
    create_resp = client.call(
        user_keys[0],
        "POST",
        "/groups",
        route_key="POST /groups",
        body={
            "groupName": group_name,
            "budgetMin": 300,
            "budgetMax": 700,
            "displayName": f"User-{user_keys[0]}",
        },
    )
    assert create_resp.status == 201
    group_id = create_resp.data["group"]["groupId"]
    invite_token = create_resp.data["inviteToken"]
    _, invite_code = invite_token.split(".", 1)

    for key in user_keys[1:]:
        join_resp = client.call(
            key,
            "POST",
            f"/groups/{group_id}/join",
            route_key="POST /groups/{id}/join",
            path_params={"id": group_id},
            body={"inviteCode": invite_code, "displayName": f"User-{key}"},
        )
        assert join_resp.status == 200

    refs_by_key: dict[str, str] = {}
    for key in user_keys:
        me_resp = client.call(
            key,
            "GET",
            f"/groups/{group_id}/me",
            route_key="GET /groups/{id}/me",
            path_params={"id": group_id},
        )
        assert me_resp.status == 200
        refs_by_key[key] = me_resp.data["memberRef"]

    return group_id, refs_by_key


def test_e2e_1_happy_path_5_users_create_join_wishlist_exclusions_draw_reveal(e2e_client: E2EClient):
    users = ["e2e-u1", "e2e-u2", "e2e-u3", "e2e-u4", "e2e-u5"]
    group_id, refs_by_key = _create_and_join(e2e_client, users)

    for key in users:
        wl_resp = e2e_client.call(
            key,
            "PUT",
            f"/groups/{group_id}/wishlist",
            route_key="PUT /groups/{id}/wishlist",
            path_params={"id": group_id},
            body={"items": [f"scarf-{key}", f"tea-{key}"]},
        )
        assert wl_resp.status == 200

    # u1 excludes u2 (directed exclusion)
    excl_resp = e2e_client.call(
        "e2e-u1",
        "PUT",
        f"/groups/{group_id}/exclusions",
        route_key="PUT /groups/{id}/exclusions",
        path_params={"id": group_id},
        body={"excludedMemberRefs": [refs_by_key["e2e-u2"]]},
    )
    assert excl_resp.status == 200

    draw_resp = e2e_client.call(
        "e2e-u1",
        "POST",
        f"/groups/{group_id}/draw",
        route_key="POST /groups/{id}/draw",
        path_params={"id": group_id},
    )
    assert draw_resp.status == 200
    assert draw_resp.data["status"] == "DRAWN"
    assert draw_resp.data["drawVersion"] == 1
    assert all(draw_resp.data["integrityReport"]["checks"].values())

    integrity_resp = e2e_client.call(
        "e2e-u3",
        "GET",
        f"/groups/{group_id}/integrity",
        route_key="GET /groups/{id}/integrity",
        path_params={"id": group_id},
    )
    assert integrity_resp.status == 200
    assert integrity_resp.data["integrityReport"] == draw_resp.data["integrityReport"]

    revealed_recipients: dict[str, str] = {}
    for key in users:
        rev_resp = e2e_client.call(
            key,
            "GET",
            f"/groups/{group_id}/reveal",
            route_key="GET /groups/{id}/reveal",
            path_params={"id": group_id},
        )
        assert rev_resp.status == 200
        rec_name = rev_resp.data["recipient"]["displayName"]
        assert rec_name != f"User-{key}"
        revealed_recipients[key] = rec_name

    assert revealed_recipients["e2e-u1"] != "User-e2e-u2"
    assert set(revealed_recipients.values()) == {f"User-{k}" for k in users}


def test_e2e_2_impossible_draw_returns_422_and_keeps_group_open(e2e_client: E2EClient):
    users = ["e2e-imp1", "e2e-imp2", "e2e-imp3", "e2e-imp4"]
    group_id, refs_by_key = _create_and_join(e2e_client, users)

    # First 3 users all exclude the 4th user -> impossible draw.
    for key in users[:3]:
        resp = e2e_client.call(
            key,
            "PUT",
            f"/groups/{group_id}/exclusions",
            route_key="PUT /groups/{id}/exclusions",
            path_params={"id": group_id},
            body={"excludedMemberRefs": [refs_by_key["e2e-imp4"]]},
        )
        assert resp.status == 200

    draw_resp = e2e_client.call(
        "e2e-imp1",
        "POST",
        f"/groups/{group_id}/draw",
        route_key="POST /groups/{id}/draw",
        path_params={"id": group_id},
    )
    assert draw_resp.status == 422
    assert draw_resp.error["code"] == "NO_VALID_MATCHING"

    group_resp = e2e_client.call(
        "e2e-imp1",
        "GET",
        f"/groups/{group_id}",
        route_key="GET /groups/{id}",
        path_params={"id": group_id},
    )
    assert group_resp.status == 200
    assert group_resp.data["status"] == "OPEN"


def test_e2e_3_withdraw_before_reveal_redraw_valid(e2e_client: E2EClient):
    users = ["e2e-wd1", "e2e-wd2", "e2e-wd3", "e2e-wd4"]
    group_id, _ = _create_and_join(e2e_client, users)

    draw_resp = e2e_client.call(
        "e2e-wd1",
        "POST",
        f"/groups/{group_id}/draw",
        route_key="POST /groups/{id}/draw",
        path_params={"id": group_id},
    )
    assert draw_resp.status == 200

    wd_resp = e2e_client.call(
        "e2e-wd4",
        "POST",
        f"/groups/{group_id}/withdraw",
        route_key="POST /groups/{id}/withdraw",
        path_params={"id": group_id},
    )
    assert wd_resp.status == 200
    assert wd_resp.data == {
        "outcome": "REDRAWN",
        "groupStatus": "DRAWN",
        "drawVersion": 2,
    }

    remaining = ["e2e-wd1", "e2e-wd2", "e2e-wd3"]
    rec_names = set()
    for key in remaining:
        rev = e2e_client.call(
            key,
            "GET",
            f"/groups/{group_id}/reveal",
            route_key="GET /groups/{id}/reveal",
            path_params={"id": group_id},
        )
        assert rev.status == 200
        assert rev.data["drawVersion"] == 2
        rec_names.add(rev.data["recipient"]["displayName"])
    assert rec_names == {f"User-{k}" for k in remaining}


def test_e2e_4_withdraw_before_reveal_redraw_impossible_reopens_group(e2e_client: E2EClient):
    users = ["e2e-inv1", "e2e-inv2", "e2e-inv3"]
    group_id, _ = _create_and_join(e2e_client, users)

    draw_resp = e2e_client.call(
        "e2e-inv1",
        "POST",
        f"/groups/{group_id}/draw",
        route_key="POST /groups/{id}/draw",
        path_params={"id": group_id},
    )
    assert draw_resp.status == 200

    wd_resp = e2e_client.call(
        "e2e-inv3",
        "POST",
        f"/groups/{group_id}/withdraw",
        route_key="POST /groups/{id}/withdraw",
        path_params={"id": group_id},
    )
    assert wd_resp.status == 200
    assert wd_resp.data == {
        "outcome": "DRAW_INVALIDATED",
        "groupStatus": "OPEN",
        "drawVersion": 2,
    }

    integrity_resp = e2e_client.call(
        "e2e-inv1",
        "GET",
        f"/groups/{group_id}/integrity",
        route_key="GET /groups/{id}/integrity",
        path_params={"id": group_id},
    )
    assert integrity_resp.status == 200
    assert integrity_resp.data["integrityReport"] is None


def test_e2e_5_withdraw_after_reveal_creates_rescue_task_and_marks_recipient_withdrawn(
    e2e_client: E2EClient,
):
    users = ["e2e-rev1", "e2e-rev2", "e2e-rev3", "e2e-rev4"]
    group_id, _ = _create_and_join(e2e_client, users)

    assert (
        e2e_client.call(
            "e2e-rev1",
            "POST",
            f"/groups/{group_id}/draw",
            route_key="POST /groups/{id}/draw",
            path_params={"id": group_id},
        ).status
        == 200
    )

    # Everyone reveals so we know who gave to whom in the test process.
    givers_to: dict[str, str] = {}
    recipients_of: dict[str, str] = {}
    for key in users:
        rev = e2e_client.call(
            key,
            "GET",
            f"/groups/{group_id}/reveal",
            route_key="GET /groups/{id}/reveal",
            path_params={"id": group_id},
        )
        assert rev.status == 200
        rec_name = rev.data["recipient"]["displayName"]
        recipients_of[key] = rec_name
        givers_to[rec_name] = key

    leaver = "e2e-rev2"
    leaver_recipient_name = recipients_of[leaver]
    giver_to_leaver = givers_to[f"User-{leaver}"]

    wd_resp = e2e_client.call(
        leaver,
        "POST",
        f"/groups/{group_id}/withdraw",
        route_key="POST /groups/{id}/withdraw",
        path_params={"id": group_id},
    )
    assert wd_resp.status == 200
    assert wd_resp.data["outcome"] == "FROZEN_RESCUE_CREATED"

    # Organizer sees rescue task; non-organizer gets 403.
    tasks_org = e2e_client.call(
        "e2e-rev1",
        "GET",
        f"/groups/{group_id}/rescue-tasks",
        route_key="GET /groups/{id}/rescue-tasks",
        path_params={"id": group_id},
    )
    assert tasks_org.status == 200
    assert len(tasks_org.data["tasks"]) == 1
    task = tasks_org.data["tasks"][0]
    assert task["recipientDisplayName"] == leaver_recipient_name
    assert task["status"] == "OPEN"

    assert (
        e2e_client.call(
            "e2e-rev3",
            "GET",
            f"/groups/{group_id}/rescue-tasks",
            route_key="GET /groups/{id}/rescue-tasks",
            path_params={"id": group_id},
        ).status
        == 403
    )

    # Giver whose recipient left sees recipientWithdrawn=True.
    affected_reveal = e2e_client.call(
        giver_to_leaver,
        "GET",
        f"/groups/{group_id}/reveal",
        route_key="GET /groups/{id}/reveal",
        path_params={"id": group_id},
    )
    assert affected_reveal.status == 200
    assert affected_reveal.data["recipientWithdrawn"] is True
    assert affected_reveal.data["recipient"]["wishlist"] == []
    assert affected_reveal.data["recipient"]["winterWishText"] is None

    # Organizer resolves rescue task and completes the group.
    resolved = e2e_client.call(
        "e2e-rev1",
        "POST",
        f"/groups/{group_id}/rescue-tasks/{task['taskId']}/resolve",
        route_key="POST /groups/{id}/rescue-tasks/{taskId}/resolve",
        path_params={"id": group_id, "taskId": task["taskId"]},
    )
    assert resolved.status == 200
    assert resolved.data["task"]["status"] == "RESOLVED"

    completed = e2e_client.call(
        "e2e-rev1",
        "POST",
        f"/groups/{group_id}/complete",
        route_key="POST /groups/{id}/complete",
        path_params={"id": group_id},
    )
    assert completed.status == 200
    assert completed.data == {"status": "COMPLETED"}


def test_e2e_6_non_organizer_draw_403_and_outsider_404(e2e_client: E2EClient):
    users = ["e2e-auth1", "e2e-auth2", "e2e-auth3"]
    group_id, _ = _create_and_join(e2e_client, users)

    non_org_draw = e2e_client.call(
        "e2e-auth2",
        "POST",
        f"/groups/{group_id}/draw",
        route_key="POST /groups/{id}/draw",
        path_params={"id": group_id},
    )
    assert non_org_draw.status == 403
    assert non_org_draw.error["code"] == "FORBIDDEN"

    for method, path, rk in (
        ("GET", f"/groups/{group_id}", "GET /groups/{id}"),
        ("POST", f"/groups/{group_id}/draw", "POST /groups/{id}/draw"),
        ("GET", f"/groups/{group_id}/reveal", "GET /groups/{id}/reveal"),
        ("POST", f"/groups/{group_id}/withdraw", "POST /groups/{id}/withdraw"),
    ):
        outsider_resp = e2e_client.call(
            "e2e-outsider",
            method,
            path,
            route_key=rk,
            path_params={"id": group_id},
        )
        assert outsider_resp.status == 404
        assert outsider_resp.error["code"] == "NOT_FOUND"
