#!/usr/bin/env python3
"""P3-10 — exercise the deployed dev API's authz and privacy boundaries.

This suite uses only the six confirmed demo users recorded by scripts/seed.py
in the git-ignored .warmwish-dev-demo.json. It never prints usernames,
passwords, ID tokens, member refs, invitation codes, or assignment pairs.
"""

from __future__ import annotations

import argparse
import ast
import base64
import concurrent.futures
from contextlib import contextmanager
import json
import os
import re
import secrets
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
ROOT = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from m2_common import (  # noqa: E402
    REGION,
    ApiFailure,
    ScriptError,
    add_group_to_state,
    api_request,
    get_id_token,
    load_stack_config,
    member_refs,
    new_session,
    read_state,
    require_success,
    state_path,
)


class SecurityFailure(ScriptError):
    """A failed live security assertion with no sensitive values in the text."""


@dataclass(frozen=True)
class RouteProbe:
    key: str
    method: str
    path: str
    body: dict[str, Any] | None
    group_scoped: bool


@dataclass(frozen=True)
class HttpResponse:
    status: int
    payload: dict[str, Any]
    headers: dict[str, str]


def load_route_table() -> dict[str, str]:
    """Read the literal route table from app.py without importing handlers."""
    source_path = ROOT / "backend" / "app.py"
    tree = ast.parse(source_path.read_text(encoding="utf-8"), filename=str(source_path))
    for statement in tree.body:
        if not isinstance(statement, ast.AnnAssign):
            continue
        if not isinstance(statement.target, ast.Name) or statement.target.id != "ROUTES":
            continue
        value = ast.literal_eval(statement.value)
        if not isinstance(value, dict) or not all(
            isinstance(key, str) and isinstance(handler, str)
            for key, handler in value.items()
        ):
            raise SecurityFailure("The app route table is not a literal string mapping")
        return value
    raise SecurityFailure("Could not find the app route table")


def route_probes(group_id: str) -> list[RouteProbe]:
    routes = load_route_table()
    if len(routes) != 25:
        raise SecurityFailure("The deployed contract expects 25 API routes")
    if any("assignment" in f"{key} {handler}".lower() for key, handler in routes.items()):
        raise SecurityFailure("A route appears to expose assignments")

    paths = {
        "POST /groups": ("POST", "/groups", {"groupName": "Security probe", "budgetMin": 1, "budgetMax": 2, "displayName": "Probe"}),
        "GET /groups": ("GET", "/groups", None),
    }
    for key in routes:
        if key in paths:
            continue
        method, template = key.split(" ", 1)
        path = template.replace("{id}", group_id).replace("{taskId}", "t-security-probe")
        body: dict[str, Any] | None = None
        if key == "POST /groups/{id}/join":
            body = {"inviteCode": "invalid-security-probe", "displayName": "Probe"}
        elif key == "PUT /groups/{id}/settings":
            body = {"groupName": "Probe", "budgetMin": 1, "budgetMax": 2}
        elif key == "PUT /groups/{id}/wishlist":
            body = {"items": []}
        elif key == "PUT /groups/{id}/delivery-preferences":
            body = {"preferences": {"method": "HOST", "instructions": "Security probe"}}
        elif key == "PUT /groups/{id}/gift-progress":
            body = {"status": "PLANNING"}
        elif key == "PUT /groups/{id}/exclusions":
            body = {"excludedMemberRefs": []}
        elif key == "PUT /groups/{id}/wish":
            body = {"text": "Security probe"}
        elif key == "POST /groups/{id}/kindness":
            body = {"challengeId": "kc-01"}
        elif key == "PUT /groups/{id}/kindness":
            body = {"tasks": [], "version": 0}
        elif method == "POST":
            body = {}
        paths[key] = (method, path, body)

    if set(paths) != set(routes):
        raise SecurityFailure("A route is missing from the live security probe manifest")
    return [
        RouteProbe(key, *paths[key], group_scoped=("/groups/{id}" in key))
        for key in routes
    ]


def _request(
    api_url: str,
    method: str,
    path: str,
    *,
    token: str | None = None,
    body: dict[str, Any] | None = None,
    origin: str | None = None,
) -> HttpResponse:
    headers = {"Accept": "application/json"}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    if origin:
        headers["Origin"] = origin
    data = json.dumps(body).encode("utf-8") if body is not None else None
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = Request(
        f"{api_url.rstrip('/')}/{path.lstrip('/')}",
        data=data,
        headers=headers,
        method=method,
    )
    try:
        with urlopen(request, timeout=20) as response:
            status, raw, response_headers = response.status, response.read(), response.headers
    except HTTPError as exc:
        status, raw, response_headers = exc.code, exc.read(), exc.headers
    except URLError as exc:
        raise SecurityFailure("Could not reach the deployed dev API") from exc
    try:
        payload = json.loads(raw.decode("utf-8")) if raw else {}
    except (UnicodeDecodeError, json.JSONDecodeError):
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    return HttpResponse(
        status,
        payload,
        {key.lower(): value for key, value in response_headers.items()},
    )


def _data(response: HttpResponse) -> dict[str, Any]:
    value = response.payload.get("data", response.payload)
    return value if isinstance(value, dict) else {}


def _expect_status(response: HttpResponse, expected: int, operation: str) -> None:
    if response.status != expected:
        error = response.payload.get("error")
        code = error.get("code") if isinstance(error, dict) else "unknown"
        raise SecurityFailure(f"{operation}: expected HTTP {expected}, received {response.status} ({code})")


def _contains_private_key(value: Any) -> bool:
    forbidden = {
        "sub",
        "usersub",
        "giversub",
        "recipientsub",
        "assignments",
        "assignmentlist",
    }
    if isinstance(value, dict):
        return any(
            str(key).replace("_", "").lower() in forbidden or _contains_private_key(item)
            for key, item in value.items()
        )
    if isinstance(value, list):
        return any(_contains_private_key(item) for item in value)
    return False


class DevSecuritySuite:
    def __init__(self, profile: str):
        self.session = new_session(profile)
        self.config = load_stack_config(self.session, "dev")
        self.state_file = state_path("dev")
        self.state = read_state(self.state_file, "dev")
        users = self.state.get("users")
        if not isinstance(users, list) or len(users) < 5:
            raise SecurityFailure("Run scripts/seed.py --stack dev first to create the local demo users")
        if self.state.get("userPoolId") != self.config.user_pool_id:
            raise SecurityFailure("The local demo state belongs to a different Cognito pool")
        self.users = users
        cognito = self.session.client("cognito-idp", region_name=REGION)
        self.tokens = [get_id_token(cognito, self.config, user) for user in users]
        self.subs = [_jwt_claim(token, "sub") for token in self.tokens]
        if any(not isinstance(sub, str) or not sub for sub in self.subs):
            raise SecurityFailure("Cognito ID tokens did not contain valid subject claims")
        self.started_at_ms = int(time.time() * 1000)
        self.invite_codes: list[str] = []
        self.canary = f"P3SECURITY-{secrets.token_hex(12)}"
        self.checks = 0

    def _create_group(self, owner_index: int, join_indices: list[int]) -> tuple[str, str]:
        group_name = f"WarmWish Security {secrets.token_hex(4)}"
        status, result = api_request(
            self.config.api_url,
            "POST",
            "/groups",
            token=self.tokens[owner_index],
            body={
                "groupName": group_name,
                "budgetMin": 1,
                "budgetMax": 100,
                "displayName": self.users[owner_index]["displayName"],
            },
        )
        result = require_success(status, 201, result, "Create security test group")
        group = result.get("group")
        invite_token = result.get("inviteToken")
        if not isinstance(group, dict) or not isinstance(group.get("groupId"), str):
            raise SecurityFailure("Create group did not return a group ID")
        if not isinstance(invite_token, str) or invite_token.count(".") != 1:
            raise SecurityFailure("Create group did not return a valid invite token")
        group_id, invite_code = invite_token.split(".", 1)
        if group_id != group["groupId"]:
            raise SecurityFailure("Create group returned a mismatched invite")
        self.invite_codes.append(invite_code)
        add_group_to_state(self.state, group_id, self.state_file)
        for index in join_indices:
            join_status, _ = api_request(
                self.config.api_url,
                "POST",
                f"/groups/{group_id}/join",
                token=self.tokens[index],
                body={
                    "inviteCode": invite_code,
                    "displayName": self.users[index]["displayName"],
                },
            )
            require_success(join_status, 200, {}, "Join security test group")
        return group_id, invite_code

    def run(self) -> None:
        routes = route_probes("security-placeholder")
        group_id, _invite_code = self._create_group(0, [1, 3, 4])
        routes = route_probes(group_id)
        group_routes = [route for route in routes if route.group_scoped]
        if len(group_routes) != 23:
            raise SecurityFailure("The route table no longer has 23 group-scoped routes")

        members_response = _request(
            self.config.api_url, "GET", f"/groups/{group_id}/members", token=self.tokens[0]
        )
        _expect_status(members_response, 200, "Owner member list")
        refs = member_refs(_data(members_response))
        names = {user["displayName"] for user in (self.users[0], self.users[1], self.users[3], self.users[4])}
        if not names.issubset(refs):
            raise SecurityFailure("The active group member list omitted a test participant")
        a_ref = refs[self.users[0]["displayName"]]
        b_ref = refs[self.users[1]["displayName"]]

        self._test_auth_failures(routes)
        self._test_nonmember_404s(group_routes, group_id, token_index=2)
        self._test_private_member_data(group_id, a_ref, b_ref)
        self._test_nonorganizer_forbidden(group_id)
        self._draw_and_test_reveal_privacy(group_id)
        self._test_withdrawn_404s()
        self._test_foreign_cors()
        self._test_join_throttle(group_id)
        self._test_lambda_logs()
        print(f"P3-10 dev security suite passed: {self.checks} assertions across 23 routes.")

    def _test_auth_failures(self, routes: list[RouteProbe]) -> None:
        variants: tuple[tuple[str, str | None], ...] = (
            ("missing JWT", None),
            ("malformed JWT", "not-a-valid-jwt"),
        )
        for route in routes:
            for label, token in variants:
                response = _request(
                    self.config.api_url, route.method, route.path, token=token, body=route.body
                )
                _expect_status(response, 401, f"{label} on {route.key}")
                self.checks += 1

        # Use a real Cognito-signed ID token with a five-minute lifetime, then
        # verify API Gateway rejects it after expiry on every route. The helper
        # always restores the original dev authorizer and deletes its client.
        with self._expired_signed_id_token() as expired_token:
            for route in routes:
                response = _request(
                    self.config.api_url,
                    route.method,
                    route.path,
                    token=expired_token,
                    body=route.body,
                )
                _expect_status(response, 401, f"expired signed JWT on {route.key}")
                self.checks += 1

    @contextmanager
    def _expired_signed_id_token(self) -> Iterator[str]:
        """Issue a short-lived Cognito token in dev, then restore AWS config."""
        user_pool = self.session.client("cognito-idp", region_name=REGION)
        api_gateway = self.session.client("apigatewayv2", region_name=REGION)
        host = urlsplit(self.config.api_url).hostname or ""
        api_id = host.split(".", 1)[0]
        try:
            authorizers = api_gateway.get_authorizers(ApiId=api_id).get("Items", [])
        except Exception as exc:
            raise SecurityFailure("Could not read the dev API JWT authorizer") from exc
        jwt_authorizers = [row for row in authorizers if row.get("AuthorizerType") == "JWT"]
        if len(jwt_authorizers) != 1:
            raise SecurityFailure("Expected one JWT authorizer on the dev API")
        authorizer = jwt_authorizers[0]
        authorizer_id = authorizer.get("AuthorizerId")
        original_jwt = authorizer.get("JwtConfiguration") or {}
        original_audience = list(original_jwt.get("Audience") or [])
        issuer = original_jwt.get("Issuer")
        if not authorizer_id or not issuer or not original_audience:
            raise SecurityFailure("The dev API JWT authorizer is missing its issuer or audience")

        temporary_client_id: str | None = None
        authorizer_extended = False
        cleanup_failed = False
        try:
            response = user_pool.create_user_pool_client(
                UserPoolId=self.config.user_pool_id,
                ClientName=f"WarmWish-dev-p3-expiry-{secrets.token_hex(4)}",
                GenerateSecret=False,
                ExplicitAuthFlows=[
                    "ALLOW_ADMIN_USER_PASSWORD_AUTH",
                    "ALLOW_REFRESH_TOKEN_AUTH",
                ],
                AccessTokenValidity=5,
                IdTokenValidity=5,
                RefreshTokenValidity=1,
                TokenValidityUnits={
                    "AccessToken": "minutes",
                    "IdToken": "minutes",
                    "RefreshToken": "days",
                },
                PreventUserExistenceErrors="ENABLED",
            )
            temporary_client_id = (response.get("UserPoolClient") or {}).get("ClientId")
            if not temporary_client_id:
                raise SecurityFailure("Cognito did not create a temporary dev test client")

            api_gateway.update_authorizer(
                ApiId=api_id,
                AuthorizerId=authorizer_id,
                JwtConfiguration={
                    "Issuer": issuer,
                    "Audience": [*original_audience, temporary_client_id],
                },
            )
            authorizer_extended = True
            time.sleep(3)

            auth = user_pool.admin_initiate_auth(
                UserPoolId=self.config.user_pool_id,
                ClientId=temporary_client_id,
                AuthFlow="ADMIN_USER_PASSWORD_AUTH",
                AuthParameters={
                    "USERNAME": self.users[0]["username"],
                    "PASSWORD": self.users[0]["password"],
                },
            )
            token = (auth.get("AuthenticationResult") or {}).get("IdToken")
            expires_at = _jwt_claim(token, "exp") if isinstance(token, str) else None
            if not isinstance(token, str) or not isinstance(expires_at, int):
                raise SecurityFailure("Cognito did not return a signed ID token with an expiry")
            lifetime = expires_at - int(time.time())
            if not 180 <= lifetime <= 360:
                raise SecurityFailure("Cognito did not issue the expected short-lived test token")

            print("Waiting for the temporary Cognito ID token to expire; no token values are shown.")
            while time.time() <= expires_at + 2:
                time.sleep(min(10, max(1, expires_at + 3 - time.time())))
            yield token
        except SecurityFailure:
            raise
        except Exception as exc:
            raise SecurityFailure(
                "The temporary signed-expiry check failed; cleanup will restore the dev authorizer"
            ) from exc
        finally:
            if authorizer_extended:
                try:
                    api_gateway.update_authorizer(
                        ApiId=api_id,
                        AuthorizerId=authorizer_id,
                        JwtConfiguration={
                            "Issuer": issuer,
                            "Audience": original_audience,
                        },
                    )
                except Exception:
                    cleanup_failed = True
            if temporary_client_id:
                try:
                    user_pool.delete_user_pool_client(
                        UserPoolId=self.config.user_pool_id,
                        ClientId=temporary_client_id,
                    )
                except Exception:
                    cleanup_failed = True
            if cleanup_failed:
                raise SecurityFailure(
                    "Temporary expiry-test cleanup failed; restore the dev authorizer audience and remove its temporary Cognito client"
                )

    def _test_nonmember_404s(self, routes: list[RouteProbe], group_id: str, token_index: int) -> None:
        for route in routes:
            response = _request(
                self.config.api_url, route.method, route.path, token=self.tokens[token_index], body=route.body
            )
            _expect_status(response, 404, f"nonmember access on {route.key}")
            self.checks += 1

    def _test_private_member_data(self, group_id: str, a_ref: str, b_ref: str) -> None:
        # A second group lets the suite verify that a caller cannot swap the
        # path group id for a group they do belong to via query/body fields.
        foreign_group_id, _ = self._create_group(3, [4, 5])
        self.foreign_group_id = foreign_group_id

        # A's wishlist marker and exclusion of B must not be exposed to B.
        status, _ = api_request(
            self.config.api_url,
            "PUT",
            f"/groups/{group_id}/wishlist",
            token=self.tokens[0],
            body={"items": [self.canary]},
        )
        require_success(status, 200, {}, "Set private wishlist marker")
        status, _ = api_request(
            self.config.api_url,
            "PUT",
            f"/groups/{group_id}/exclusions",
            token=self.tokens[0],
            body={"excludedMemberRefs": [b_ref]},
        )
        require_success(status, 200, {}, "Set owner's private exclusion")
        status, _ = api_request(
            self.config.api_url,
            "PUT",
            f"/groups/{group_id}/exclusions",
            token=self.tokens[1],
            body={"excludedMemberRefs": [a_ref]},
        )
        require_success(status, 200, {}, "Set member exclusion for assignment privacy")

        query = (
            f"groupId={foreign_group_id}&sub={self.subs[0]}"
            f"&userSub={self.subs[0]}&giverSub={self.subs[0]}"
        )
        own_response = _request(
            self.config.api_url,
            "GET",
            f"/groups/{group_id}/me?{query}",
            token=self.tokens[1],
        )
        _expect_status(own_response, 200, "member identity override attempt")
        own_data = _data(own_response)
        if own_data.get("memberRef") != b_ref or self.canary in json.dumps(own_data):
            raise SecurityFailure("A member identity override exposed another member's private data")
        if own_data.get("exclusions") != [a_ref]:
            raise SecurityFailure("A member identity override returned another member's exclusions")
        self.checks += 1

        # Unknown identity fields in a write body must be rejected rather than
        # selecting a different member or group from client supplied values.
        for field, value in (
            ("sub", self.subs[0]),
            ("userSub", self.subs[0]),
            ("giverSub", self.subs[0]),
            ("groupId", foreign_group_id),
        ):
            response = _request(
                self.config.api_url,
                "PUT",
                f"/groups/{group_id}/wishlist",
                token=self.tokens[1],
                body={"items": [self.canary], field: value},
            )
            _expect_status(response, 400, f"reject spoofed {field} request-body field")
            self.checks += 1

        # A real member of group A cannot substitute A's path id with B's
        # accessible group by adding another id or subject to the request.
        path_tamper = _request(
            self.config.api_url,
            "GET",
            f"/groups/{foreign_group_id}/me?groupId={group_id}&sub={self.subs[0]}"
            f"&userSub={self.subs[0]}&giverSub={self.subs[0]}",
            token=self.tokens[1],
        )
        _expect_status(path_tamper, 404, "group path id override attempt")
        self.checks += 1

        body_path_tamper = _request(
            self.config.api_url,
            "POST",
            f"/groups/{foreign_group_id}/invite",
            token=self.tokens[1],
            body={"groupId": group_id, "sub": self.subs[0], "userSub": self.subs[0]},
        )
        _expect_status(body_path_tamper, 404, "group path id body override attempt")
        self.checks += 1

        members_response = _request(
            self.config.api_url, "GET", f"/groups/{group_id}/members", token=self.tokens[1]
        )
        _expect_status(members_response, 200, "privacy-safe members list")
        if _contains_private_key(_data(members_response)) or self.canary in json.dumps(members_response.payload):
            raise SecurityFailure("GET /members exposed a private field")
        self.checks += 1

        for path in (
            f"/groups/{group_id}",
            f"/groups/{group_id}/wishes",
            f"/groups/{group_id}/kindness",
            f"/groups/{group_id}/integrity",
        ):
            response = _request(self.config.api_url, "GET", path, token=self.tokens[1])
            _expect_status(response, 200, "member-readable group data")
            if self.canary in json.dumps(response.payload) or _contains_private_key(_data(response)):
                raise SecurityFailure("A member-readable endpoint exposed a private field")
            self.checks += 1

    def _test_nonorganizer_forbidden(self, group_id: str) -> None:
        probes = (
            ("POST", f"/groups/{group_id}/draw", {}),
            ("PUT", f"/groups/{group_id}/settings", {"groupName": "Attempt", "budgetMin": 1, "budgetMax": 2}),
            ("POST", f"/groups/{group_id}/invite", {}),
            ("GET", f"/groups/{group_id}/rescue-tasks", None),
            ("POST", f"/groups/{group_id}/rescue-tasks/t-no-such-task/resolve", {}),
        )
        for method, path, body in probes:
            response = _request(self.config.api_url, method, path, token=self.tokens[1], body=body)
            _expect_status(response, 403, f"nonorganizer action {method} group resource")
            self.checks += 1

    def _draw_and_test_reveal_privacy(self, group_id: str) -> None:
        status, draw = api_request(
            self.config.api_url, "POST", f"/groups/{group_id}/draw", token=self.tokens[0], body={}
        )
        require_success(status, 200, draw, "Draw security test group")
        if _contains_private_key(draw):
            raise SecurityFailure("Draw response exposed assignment data")
        report = draw.get("integrityReport") or {}
        checks = report.get("checks") or {}
        if len(checks) != 6 or not all(value is True for value in checks.values()):
            raise SecurityFailure("Draw integrity response did not contain six passing checks")
        self.checks += 1

        a_response = _request(
            self.config.api_url, "GET", f"/groups/{group_id}/reveal", token=self.tokens[0]
        )
        _expect_status(a_response, 200, "organizer own reveal")
        a_data = _data(a_response)
        _expect_reveal_shape(a_data)

        foreign_group_id = getattr(self, "foreign_group_id", "group-not-accessible")
        tamper_query = (
            f"groupId={foreign_group_id}&sub={self.subs[0]}"
            f"&userSub={self.subs[0]}&giverSub={self.subs[0]}"
        )
        b_response = _request(
            self.config.api_url,
            "GET",
            f"/groups/{group_id}/reveal?{tamper_query}",
            token=self.tokens[1],
            body={
                "groupId": foreign_group_id,
                "sub": self.subs[0],
                "userSub": self.subs[0],
                "giverSub": self.subs[0],
            },
        )
        _expect_status(b_response, 200, "member own reveal with identity overrides")
        b_data = _data(b_response)
        _expect_reveal_shape(b_data)
        if b_data.get("recipient", {}).get("displayName") == self.users[0]["displayName"]:
            raise SecurityFailure("The member received the organizer's excluded assignment")
        if a_data.get("recipient", {}).get("displayName") == self.users[1]["displayName"]:
            raise SecurityFailure("The organizer received the member's excluded assignment")
        if b_data.get("recipient") == a_data.get("recipient"):
            raise SecurityFailure("Two members received the same recipient")
        if self.canary in json.dumps(b_data):
            raise SecurityFailure("A member reveal exposed the organizer's private wishlist")
        self.checks += 2

        # The API intentionally returns only the caller's match from this route.
        if set(a_data) - {"drawVersion", "recipientWithdrawn", "recipient", "budgetMin", "budgetMax"}:
            raise SecurityFailure("Organizer reveal returned unexpected assignment fields")
        if set(b_data) - {"drawVersion", "recipientWithdrawn", "recipient", "budgetMin", "budgetMax"}:
            raise SecurityFailure("Member reveal returned unexpected assignment fields")
        self.checks += 1

        for method, path, body in (
            ("POST", f"/groups/{group_id}/complete", {}),
            ("GET", f"/groups/{group_id}/rescue-tasks", None),
            ("POST", f"/groups/{group_id}/rescue-tasks/t-no-such-task/resolve", {}),
        ):
            response = _request(self.config.api_url, method, path, token=self.tokens[1], body=body)
            _expect_status(response, 403, "nonorganizer lifecycle action")
            self.checks += 1

    def _test_withdrawn_404s(self) -> None:
        group_id, invite_code = self._create_group(0, [1])
        withdrawal = _request(
            self.config.api_url, "POST", f"/groups/{group_id}/withdraw", token=self.tokens[1], body={}
        )
        _expect_status(withdrawal, 200, "member withdrawal")
        for route in route_probes(group_id):
            if not route.group_scoped or route.key == "POST /groups/{id}/join":
                continue
            response = _request(
                self.config.api_url,
                route.method,
                route.path,
                token=self.tokens[1],
                body=route.body,
            )
            _expect_status(response, 404, f"withdrawn member access on {route.key}")
            self.checks += 1

        # The public contract has one explicit exception: a withdrawn user
        # cannot rejoin and receives ALREADY_MEMBER (409), rather than 404.
        rejoin = _request(
            self.config.api_url,
            "POST",
            f"/groups/{group_id}/join",
            token=self.tokens[1],
            body={"inviteCode": invite_code, "displayName": self.users[1]["displayName"]},
        )
        _expect_status(rejoin, 409, "withdrawn member rejoin")
        if (rejoin.payload.get("error") or {}).get("code") != "ALREADY_MEMBER":
            raise SecurityFailure("Withdrawn member rejoin did not return ALREADY_MEMBER")
        self.checks += 1

    def _test_foreign_cors(self) -> None:
        response = _request(
            self.config.api_url,
            "GET",
            "/groups",
            token=self.tokens[0],
            origin="https://not-warmwish.invalid",
        )
        _expect_status(response, 200, "foreign-origin API request")
        if "access-control-allow-origin" in response.headers:
            raise SecurityFailure("The API allowed a foreign CORS origin")
        self.checks += 1

    def _test_join_throttle(self, group_id: str) -> None:
        path = f"/groups/{group_id}/join"
        body = {"inviteCode": "invalid-throttle-probe", "displayName": "Probe"}
        with concurrent.futures.ThreadPoolExecutor(max_workers=64) as pool:
            futures = [
                pool.submit(
                    _request,
                    self.config.api_url,
                    "POST",
                    path,
                    token=self.tokens[2],
                    body=body,
                )
                for _ in range(64)
            ]
            responses = [future.result() for future in futures]
        if not any(response.status == 429 for response in responses):
            status_counts: dict[int, int] = {}
            for response in responses:
                status_counts[response.status] = status_counts.get(response.status, 0) + 1
            summary = ", ".join(
                f"{status}:{count}" for status, count in sorted(status_counts.items())
            )
            raise SecurityFailure(
                f"The /join request burst did not observe an HTTP 429 throttle ({summary})"
            )
        self.checks += 1

    def _test_lambda_logs(self) -> None:
        log_group = f"/aws/lambda/WarmWish-{self.config.stage}"
        logs = self.session.client("logs", region_name=REGION)
        needles = [
            *self.tokens,
            *self.subs,
            *self.invite_codes,
            self.canary,
            *(user["username"] for user in self.users[:5]),
        ]
        try:
            response = logs.filter_log_events(
                logGroupName=log_group,
                startTime=self.started_at_ms,
                interleaved=True,
            )
        except Exception as exc:
            raise SecurityFailure("Could not scan the dev Lambda log group; allow logs:FilterLogEvents") from exc
        while True:
            for event in response.get("events", []):
                message = event.get("message", "")
                for needle in needles:
                    if needle and needle in message:
                        raise SecurityFailure("A sensitive test value appeared in the Lambda log group")
                if re.search(r"\b(giverSub|recipientSub|assignments)\b", message, re.IGNORECASE):
                    raise SecurityFailure("Assignment data appeared in the Lambda log group")
            token = response.get("nextToken")
            if not token:
                break
            response = logs.filter_log_events(
                logGroupName=log_group,
                startTime=self.started_at_ms,
                interleaved=True,
                nextToken=token,
            )
        self.checks += 1


def _jwt_claim(token: str, claim: str) -> Any:
    try:
        encoded = token.split(".")[1]
        payload = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
        return json.loads(payload.decode("utf-8")).get(claim)
    except (IndexError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
        return None


def _expect_reveal_shape(data: dict[str, Any]) -> None:
    if data.get("recipientWithdrawn") is True:
        raise SecurityFailure("A security test member unexpectedly received a withdrawn recipient")
    recipient = data.get("recipient")
    if not isinstance(recipient, dict) or not isinstance(recipient.get("displayName"), str):
        raise SecurityFailure("Reveal did not return the caller's expected recipient")
    if _contains_private_key(data):
        raise SecurityFailure("Reveal exposed a private subject or assignment-list field")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stack", required=True, choices=("dev",), help="security tests are dev-only")
    parser.add_argument(
        "--profile",
        default=os.environ.get("AWS_PROFILE", "warmwish"),
        help="AWS CLI profile (default: AWS_PROFILE or warmwish)",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        DevSecuritySuite(args.profile).run()
    except (ScriptError, ApiFailure) as exc:
        print(f"security suite failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
