#!/usr/bin/env python3
"""Shared safe helpers for the Part 3 M2 seed and smoke scripts."""

from __future__ import annotations

import json
import os
import secrets
import string
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import boto3
from boto3.dynamodb.conditions import Key


REGION = "ap-south-1"
ROOT = Path(__file__).resolve().parents[1]
STACK_NAMES = {"dev": "warmwish-dev", "prod": "warmwish-prod"}
INTEGRITY_CHECKS = (
    "noSelfAssignments",
    "exclusionsRespected",
    "everyGiverHasOneRecipient",
    "everyRecipientAppearsOnce",
    "noPartialAssignments",
    "savedAtomically",
)


@dataclass(frozen=True)
class StackConfig:
    stage: str
    stack_name: str
    api_url: str
    user_pool_id: str
    user_pool_client_id: str
    groups_table: str
    members_table: str
    assignments_table: str


class ScriptError(RuntimeError):
    """An actionable, non-sensitive script failure."""


class ApiFailure(ScriptError):
    def __init__(self, status: int, code: str):
        self.status = status
        self.code = code
        super().__init__(f"API request failed: HTTP {status}, {code}")


def new_session(profile: str) -> boto3.Session:
    return boto3.Session(profile_name=profile, region_name=REGION)


def state_path(stage: str) -> Path:
    return ROOT / f".warmwish-{stage}-demo.json"


def load_stack_config(session: boto3.Session, stage: str) -> StackConfig:
    if stage not in STACK_NAMES:
        raise ScriptError("stack must be dev or prod")
    stack_name = STACK_NAMES[stage]
    try:
        response = session.client("cloudformation", region_name=REGION).describe_stacks(
            StackName=stack_name
        )
    except Exception as exc:
        raise ScriptError(
            f"Could not read CloudFormation stack {stack_name} in {REGION}; "
            "check the AWS profile and that the stack is deployed"
        ) from exc

    stacks = response.get("Stacks", [])
    if not stacks or not stacks[0].get("StackStatus", "").endswith("_COMPLETE"):
        status = stacks[0].get("StackStatus", "missing") if stacks else "missing"
        raise ScriptError(f"Stack {stack_name} is not ready (status: {status})")
    outputs = {row["OutputKey"]: row["OutputValue"] for row in stacks[0].get("Outputs", [])}
    required = (
        "ApiUrl",
        "UserPoolId",
        "UserPoolClientId",
        "GroupsTableName",
        "MembersTableName",
        "AssignmentsTableName",
    )
    missing = [key for key in required if not outputs.get(key)]
    if missing:
        raise ScriptError(f"Stack {stack_name} is missing outputs: {', '.join(missing)}")
    return StackConfig(
        stage=stage,
        stack_name=stack_name,
        api_url=outputs["ApiUrl"].rstrip("/"),
        user_pool_id=outputs["UserPoolId"],
        user_pool_client_id=outputs["UserPoolClientId"],
        groups_table=outputs["GroupsTableName"],
        members_table=outputs["MembersTableName"],
        assignments_table=outputs["AssignmentsTableName"],
    )


def write_state(path: Path, state: dict[str, Any]) -> None:
    """Atomically write local demo credentials to the git-ignored state file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            delete=False,
            prefix=f"{path.name}.",
            suffix=".tmp",
        ) as temp_file:
            temp_name = temp_file.name
            json.dump(state, temp_file, indent=2)
            temp_file.write("\n")
        os.replace(temp_name, path)
    finally:
        if temp_name and os.path.exists(temp_name):
            os.unlink(temp_name)


def read_state(path: Path, stage: str) -> dict[str, Any]:
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ScriptError(
            f"No demo state for {stage}; run scripts/seed.py --stack {stage} first"
        ) from exc
    except (OSError, json.JSONDecodeError) as exc:
        raise ScriptError(f"Demo state file is unreadable: {path}") from exc
    if state.get("stack") != stage or not isinstance(state.get("users"), list):
        raise ScriptError("Demo state does not match the selected stack")
    return state


def generate_password(length: int = 28) -> str:
    """Generate a password that meets the stack's upper/lower/digit policy."""
    if length < 12:
        raise ValueError("password length must be at least 12")
    groups = (string.ascii_uppercase, string.ascii_lowercase, string.digits, "!@#$%^&*()-_+=")
    chars = [secrets.choice(group) for group in groups]
    chars.extend(secrets.choice("".join(groups)) for _ in range(length - len(chars)))
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def create_confirmed_demo_user(
    cognito: Any,
    *,
    pool_id: str,
    stage: str,
    ordinal: int,
) -> dict[str, str]:
    """Create a verified, non-mailing test account with a random local password."""
    for _ in range(3):
        username = f"warmwish-{stage}-{ordinal}-{secrets.token_hex(5)}@example.com"
        password = generate_password()
        display_name = f"Demo Helper {ordinal}"
        try:
            cognito.admin_create_user(
                UserPoolId=pool_id,
                Username=username,
                UserAttributes=[
                    {"Name": "email", "Value": username},
                    {"Name": "email_verified", "Value": "true"},
                    {"Name": "name", "Value": display_name},
                ],
                MessageAction="SUPPRESS",
            )
        except cognito.exceptions.UsernameExistsException:
            continue
        cognito.admin_set_user_password(
            UserPoolId=pool_id,
            Username=username,
            Password=password,
            Permanent=True,
        )
        user = cognito.admin_get_user(UserPoolId=pool_id, Username=username)
        if user.get("UserStatus") != "CONFIRMED":
            raise ScriptError(f"Cognito did not confirm demo user {ordinal}")
        return {"username": username, "password": password, "displayName": display_name}
    raise ScriptError(f"Could not allocate a unique Cognito username for demo user {ordinal}")


def get_id_token(cognito: Any, config: StackConfig, user: dict[str, str]) -> str:
    try:
        response = cognito.admin_initiate_auth(
            UserPoolId=config.user_pool_id,
            ClientId=config.user_pool_client_id,
            AuthFlow="ADMIN_USER_PASSWORD_AUTH",
            AuthParameters={"USERNAME": user["username"], "PASSWORD": user["password"]},
        )
    except Exception as exc:
        raise ScriptError("Cognito admin sign-in failed for a demo user") from exc
    token = (response.get("AuthenticationResult") or {}).get("IdToken")
    if not token:
        raise ScriptError("Cognito did not return an ID token for a demo user")
    return token


def api_request(
    api_url: str,
    method: str,
    path: str,
    *,
    token: str,
    body: dict[str, Any] | None = None,
) -> tuple[int, dict[str, Any]]:
    url = f"{api_url.rstrip('/')}/{path.lstrip('/')}"
    headers = {"Accept": "application/json", "Authorization": f"Bearer {token}"}
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    request = Request(url, data=data, headers=headers, method=method)
    try:
        with urlopen(request, timeout=20) as response:
            status = response.status
            raw = response.read()
    except HTTPError as exc:
        raw = exc.read()
        status = exc.code
    except URLError as exc:
        raise ScriptError("Could not reach the WarmWish API") from exc

    try:
        payload = json.loads(raw.decode("utf-8")) if raw else {}
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ApiFailure(status, "NON_JSON_RESPONSE") from None
    if not isinstance(payload, dict):
        raise ApiFailure(status, "INVALID_RESPONSE")
    if status >= 400:
        error = payload.get("error")
        code = error.get("code") if isinstance(error, dict) else None
        raise ApiFailure(status, str(code or f"HTTP_{status}"))
    data_payload = payload.get("data", payload)
    if not isinstance(data_payload, dict):
        raise ApiFailure(status, "INVALID_DATA_ENVELOPE")
    return status, data_payload


def add_group_to_state(state: dict[str, Any], group_id: str, path: Path) -> None:
    ids = state.setdefault("groupIds", [])
    if group_id not in ids:
        ids.append(group_id)
        write_state(path, state)


def reset_demo(session: boto3.Session, config: StackConfig, state_file: Path) -> None:
    """Delete only groups and test accounts recorded in this stack's local state."""
    state = read_state(state_file, config.stage)
    if state.get("userPoolId") != config.user_pool_id:
        raise ScriptError("Demo state belongs to a different Cognito pool")

    dynamodb = session.resource("dynamodb", region_name=REGION)
    for table_name in (config.assignments_table, config.members_table, config.groups_table):
        table = dynamodb.Table(table_name)
        key_names = [part["AttributeName"] for part in table.key_schema]
        for group_id in state.get("groupIds", []):
            response = table.query(KeyConditionExpression=Key("groupId").eq(group_id))
            items = list(response.get("Items", []))
            while response.get("LastEvaluatedKey"):
                response = table.query(
                    KeyConditionExpression=Key("groupId").eq(group_id),
                    ExclusiveStartKey=response["LastEvaluatedKey"],
                )
                items.extend(response.get("Items", []))
            if items:
                with table.batch_writer() as batch:
                    for item in items:
                        batch.delete_item(Key={name: item[name] for name in key_names})

    cognito = session.client("cognito-idp", region_name=REGION)
    for user in state.get("users", []):
        try:
            cognito.admin_delete_user(
                UserPoolId=config.user_pool_id,
                Username=user["username"],
            )
        except cognito.exceptions.UserNotFoundException:
            pass
    state_file.unlink(missing_ok=True)


def require_success(
    actual_status: int,
    expected_status: int,
    data: dict[str, Any],
    operation: str,
) -> dict[str, Any]:
    if actual_status != expected_status:
        raise ScriptError(f"{operation} returned unexpected HTTP status {actual_status}")
    return data


def member_refs(data: dict[str, Any]) -> dict[str, str]:
    members = data.get("members")
    if not isinstance(members, list):
        raise ScriptError("GET /members returned an invalid response")
    refs: dict[str, str] = {}
    for member in members:
        if not isinstance(member, dict):
            continue
        name = member.get("displayName")
        ref = member.get("memberRef")
        if isinstance(name, str) and isinstance(ref, str):
            refs[name] = ref
    return refs
