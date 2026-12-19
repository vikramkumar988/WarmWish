"""Mocked API-flow tests for the P3-08 seed and P3-09 smoke scripts."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import seed
import smoke_test
from m2_common import INTEGRITY_CHECKS, ScriptError, StackConfig


def _config(stage="dev"):
    return StackConfig(
        stage=stage,
        stack_name=f"warmwish-{stage}",
        api_url=f"https://api.example/{stage}",
        user_pool_id=f"pool-{stage}",
        user_pool_client_id=f"client-{stage}",
        groups_table=f"Groups-{stage}",
        members_table=f"Members-{stage}",
        assignments_table=f"Assignments-{stage}",
    )


def _users(count=6):
    return [
        {
            "username": f"demo-{index}@example.com",
            "password": f"unused-secret-{index}",
            "displayName": f"Demo Helper {index + 1}",
        }
        for index in range(count)
    ]


class _Session:
    def client(self, service, **_kwargs):
        if service == "cognito-idp":
            return object()
        raise AssertionError(service)


class M2FlowTests(unittest.TestCase):
    def test_seed_creates_open_group_through_authenticated_api_calls(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / ".warmwish-dev-demo.json"
            users = _users()
            config = _config()
            api_calls = []

            def fake_api(_url, method, endpoint, *, token, body=None):
                api_calls.append((method, endpoint, token, body))
                if method == "POST" and endpoint == "/groups":
                    return 201, {
                        "group": {"groupId": "group-seed-1"},
                        "inviteToken": "group-seed-1.CODE123",
                    }
                if endpoint.endswith("/members") and method == "GET":
                    return 200, {
                        "members": [
                            {"displayName": user["displayName"], "memberRef": f"ref-{i}"}
                            for i, user in enumerate(users)
                        ]
                    }
                if method == "GET" and endpoint == "/groups/group-seed-1":
                    return 200, {"status": "OPEN", "memberCount": 6}
                return 200, {}

            stdout = io.StringIO()
            with (
                patch.object(seed, "new_session", return_value=_Session()),
                patch.object(seed, "load_stack_config", return_value=config),
                patch.object(seed, "state_path", return_value=path),
                patch.object(seed, "create_confirmed_demo_user", side_effect=users),
                patch.object(seed, "get_id_token", side_effect=lambda _client, _cfg, user: f"id-{user['username']}"),
                patch.object(seed, "api_request", side_effect=fake_api),
                contextlib.redirect_stdout(stdout),
            ):
                seed.run("dev", "warmwish")

            state = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(state["groupIds"], ["group-seed-1"])
            self.assertEqual(state["seedGroupId"], "group-seed-1")
            self.assertEqual(len(state["users"]), 6)
            self.assertNotIn("unused-secret", stdout.getvalue())
            self.assertEqual(sum(1 for call in api_calls if call[0] == "POST" and "/join" in call[1]), 5)
            self.assertEqual(sum(1 for call in api_calls if call[0] == "PUT" and "/wishlist" in call[1]), 6)
            exclusion = next(call for call in api_calls if call[0] == "PUT" and "/exclusions" in call[1])
            self.assertEqual(exclusion[3], {"excludedMemberRefs": ["ref-2"]})

    def test_seed_refuses_production_without_second_confirmation(self):
        with self.assertRaisesRegex(ScriptError, "--confirm-prod"):
            seed.run("prod", "warmwish")

    def test_smoke_test_checks_all_five_reveals_and_integrity(self):
        config = _config()
        users = _users()
        state = {
            "stack": "dev",
            "apiUrl": config.api_url,
            "userPoolId": config.user_pool_id,
            "users": users,
            "groupIds": [],
        }
        report = {
            "drawVersion": 1,
            "generatedAt": "2026-12-19T00:00:00Z",
            "participantCount": 5,
            "checks": {name: True for name in INTEGRITY_CHECKS},
        }
        calls = []
        user_names = {user["displayName"] for user in users[:5]}

        def fake_expect(_url, method, endpoint, *, token, expected_status=200, body=None, label):
            calls.append((method, endpoint, token, body, label))
            if method == "POST" and endpoint == "/groups":
                return {"group": {"groupId": "group-smoke-1"}, "inviteToken": "group-smoke-1.CODE"}
            if endpoint == "/groups/group-smoke-1/members":
                return {
                    "members": [
                        {"displayName": user["displayName"], "memberRef": f"ref-{index}"}
                        for index, user in enumerate(users[:5])
                    ]
                }
            if method == "POST" and endpoint.endswith("/draw"):
                return {"drawVersion": 1, "status": "DRAWN", "integrityReport": report}
            if method == "GET" and endpoint.endswith("/integrity"):
                return {"integrityReport": report}
            if method == "GET" and endpoint.endswith("/reveal"):
                index = int(token.rsplit("-", 1)[1])
                return {
                    "recipientWithdrawn": False,
                    "recipient": {"displayName": users[(index + 1) % 5]["displayName"]},
                }
            return {}

        stdout = io.StringIO()
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / ".warmwish-dev-demo.json"
            with (
                patch.object(smoke_test, "new_session", return_value=_Session()),
                patch.object(smoke_test, "load_stack_config", return_value=config),
                patch.object(smoke_test, "state_path", return_value=path),
                patch.object(smoke_test, "read_state", return_value=state),
                patch.object(
                    smoke_test,
                    "add_group_to_state",
                    side_effect=lambda current, group_id, _path: current["groupIds"].append(group_id),
                ),
                patch.object(smoke_test, "get_id_token", side_effect=lambda _client, _cfg, user: f"id-{users.index(user)}"),
                patch.object(smoke_test, "_expect", side_effect=fake_expect),
                contextlib.redirect_stdout(stdout),
            ):
                smoke_test.run("dev", "warmwish")

        self.assertIn("Smoke PASS", stdout.getvalue())
        self.assertEqual(state["groupIds"], ["group-smoke-1"])
        self.assertEqual(sum(1 for call in calls if call[1].endswith("/reveal")), 5)
        self.assertTrue(user_names)
        self.assertTrue(any(call[1].endswith("/exclusions") for call in calls))

    def test_smoke_test_refuses_production_without_second_confirmation(self):
        with self.assertRaisesRegex(ScriptError, "--confirm-prod"):
            smoke_test.run("prod", "warmwish")


if __name__ == "__main__":
    unittest.main()
