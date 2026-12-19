"""Offline unit tests for P3's M2 seed and smoke helpers."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import m2_common  # noqa: E402


class _FakeResponse:
    status = 200

    def __init__(self, body: bytes):
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return self._body


class _FakeCloudFormation:
    def __init__(self, response):
        self.response = response

    def describe_stacks(self, **kwargs):
        self.stack_name = kwargs["StackName"]
        return self.response


class _FakeSession:
    def __init__(self, response):
        self.cloudformation = _FakeCloudFormation(response)

    def client(self, service, **_kwargs):
        if service != "cloudformation":
            raise AssertionError(service)
        return self.cloudformation


class _FakeCognito:
    class exceptions:
        UsernameExistsException = type("UsernameExistsException", (Exception,), {})

    def __init__(self):
        self.created = None
        self.password = None

    def admin_create_user(self, **kwargs):
        self.created = kwargs

    def admin_set_user_password(self, **kwargs):
        self.password = kwargs

    def admin_get_user(self, **_kwargs):
        return {"UserStatus": "CONFIRMED"}


def _outputs():
    return {
        "ApiUrl": "https://api.example/dev",
        "UserPoolId": "ap-south-1_pool",
        "UserPoolClientId": "client-id",
        "GroupsTableName": "Groups-dev",
        "MembersTableName": "Members-dev",
        "AssignmentsTableName": "Assignments-dev",
    }


class M2ScriptTests(unittest.TestCase):
    def test_stack_config_comes_from_expected_cloudformation_stack(self):
        session = _FakeSession(
            {
                "Stacks": [
                    {
                        "StackStatus": "UPDATE_COMPLETE",
                        "Outputs": [
                            {"OutputKey": key, "OutputValue": value}
                            for key, value in _outputs().items()
                        ],
                    }
                ]
            }
        )

        result = m2_common.load_stack_config(session, "dev")

        self.assertEqual(session.cloudformation.stack_name, "warmwish-dev")
        self.assertEqual(result.api_url, "https://api.example/dev")
        self.assertEqual(result.user_pool_id, "ap-south-1_pool")

    def test_stack_config_rejects_missing_outputs(self):
        session = _FakeSession(
            {"Stacks": [{"StackStatus": "CREATE_COMPLETE", "Outputs": []}]}
        )
        with self.assertRaisesRegex(m2_common.ScriptError, "missing outputs"):
            m2_common.load_stack_config(session, "dev")

    def test_generated_password_meets_pool_policy(self):
        password = m2_common.generate_password()

        self.assertGreaterEqual(len(password), 12)
        self.assertRegex(password, r"[A-Z]")
        self.assertRegex(password, r"[a-z]")
        self.assertRegex(password, r"[0-9]")
        self.assertRegex(password, r"[^A-Za-z0-9]")

    def test_demo_user_creation_suppresses_email_and_confirms_account(self):
        cognito = _FakeCognito()

        user = m2_common.create_confirmed_demo_user(
            cognito,
            pool_id="pool-id",
            stage="dev",
            ordinal=1,
        )

        self.assertEqual(cognito.created["MessageAction"], "SUPPRESS")
        self.assertIn({"Name": "email_verified", "Value": "true"}, cognito.created["UserAttributes"])
        self.assertTrue(user["username"].endswith("@example.com"))
        self.assertEqual(cognito.password["Password"], user["password"])
        self.assertTrue(cognito.password["Permanent"])

    def test_api_request_unwraps_data_and_attaches_id_token(self):
        with patch("m2_common.urlopen", return_value=_FakeResponse(b'{"data":{"ok":true}}')) as opened:
            status, payload = m2_common.api_request(
                "https://api.example/dev",
                "GET",
                "/groups",
                token="test-id-token",
            )

        self.assertEqual(status, 200)
        self.assertEqual(payload, {"ok": True})
        request = opened.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.example/dev/groups")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-id-token")

    def test_api_errors_keep_only_status_and_stable_code(self):
        error_body = json.dumps(
            {"error": {"code": "FORBIDDEN", "message": "private details"}}
        ).encode()
        http_error = HTTPError(
            "https://api.example/dev/groups",
            403,
            "Forbidden",
            {},
            io.BytesIO(error_body),
        )

        with patch("m2_common.urlopen", side_effect=http_error):
            with self.assertRaises(m2_common.ApiFailure) as caught:
                m2_common.api_request(
                    "https://api.example/dev",
                    "GET",
                    "/groups",
                    token="test-id-token",
                )

        self.assertEqual((caught.exception.status, caught.exception.code), (403, "FORBIDDEN"))
        self.assertNotIn("private details", str(caught.exception))

    def test_state_file_round_trips_and_enforces_stack(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "demo.json"
            expected = {"stack": "dev", "users": [{"username": "demo@example.com"}]}
            m2_common.write_state(path, expected)

            self.assertEqual(m2_common.read_state(path, "dev"), expected)
            with self.assertRaisesRegex(m2_common.ScriptError, "does not match"):
                m2_common.read_state(path, "prod")

    def test_member_ref_helper_ignores_malformed_rows(self):
        self.assertEqual(
            m2_common.member_refs(
                {
                    "members": [
                        {"displayName": "Demo A", "memberRef": "ref-a"},
                        {"displayName": "Demo B"},
                        "invalid",
                    ]
                }
            ),
            {"Demo A": "ref-a"},
        )


if __name__ == "__main__":
    unittest.main()
