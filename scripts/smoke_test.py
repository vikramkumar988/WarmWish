#!/usr/bin/env python3
"""P3-09 — verify the five-user create/join/exclude/draw/reveal API flow."""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

from m2_common import (
    INTEGRITY_CHECKS,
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
    write_state,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--stack", required=True, choices=("dev", "prod"), help="explicit target stack"
    )
    parser.add_argument(
        "--profile",
        default=os.environ.get("AWS_PROFILE", "warmwish"),
        help="AWS CLI profile (default: AWS_PROFILE or warmwish)",
    )
    parser.add_argument(
        "--confirm-prod",
        action="store_true",
        help="required together with --stack prod",
    )
    return parser


def _expect(
    api_url: str,
    method: str,
    path: str,
    *,
    token: str,
    expected_status: int = 200,
    body: dict[str, Any] | None = None,
    label: str,
) -> dict[str, Any]:
    status, data = api_request(api_url, method, path, token=token, body=body)
    return require_success(status, expected_status, data, label)


def run(stage: str, profile: str, *, confirm_prod: bool = False) -> None:
    if stage == "prod" and not confirm_prod:
        raise ScriptError("production requires both --stack prod and --confirm-prod")
    session = new_session(profile)
    config = load_stack_config(session, stage)
    state_file = state_path(stage)
    state = read_state(state_file, stage)
    if state.get("userPoolId") != config.user_pool_id or state.get("apiUrl") != config.api_url:
        raise ScriptError("Demo state does not belong to the selected stack outputs")
    users = state.get("users", [])
    if len(users) < 6:
        raise ScriptError("Six demo users are required; run scripts/seed.py first")

    cognito = session.client("cognito-idp", region_name="ap-south-1")
    tokens = [get_id_token(cognito, config, user) for user in users[:6]]

    group_response = _expect(
        config.api_url,
        "POST",
        "/groups",
        token=tokens[0],
        expected_status=201,
        body={
            "groupName": "WarmWish M2 smoke test",
            "budgetMin": 200,
            "budgetMax": 1000,
            "displayName": users[0]["displayName"],
        },
        label="Create smoke-test group",
    )
    group = group_response.get("group")
    invite_token = group_response.get("inviteToken")
    if not isinstance(group, dict) or not isinstance(group.get("groupId"), str):
        raise ScriptError("POST /groups did not return a group ID")
    group_id = group["groupId"]
    add_group_to_state(state, group_id, state_file)
    if not isinstance(invite_token, str) or invite_token.count(".") != 1:
        raise ScriptError("POST /groups did not return a valid invite token")
    invite_group_id, invite_code = invite_token.split(".", 1)
    if invite_group_id != group_id or not invite_code:
        raise ScriptError("POST /groups returned a mismatched invite token")

    for index in range(1, 5):
        _expect(
            config.api_url,
            "POST",
            f"/groups/{group_id}/join",
            token=tokens[index],
            body={"inviteCode": invite_code, "displayName": users[index]["displayName"]},
            label=f"Join smoke-test member {index + 1}",
        )

    for index, user in enumerate(users[:5]):
        _expect(
            config.api_url,
            "PUT",
            f"/groups/{group_id}/wishlist",
            token=tokens[index],
            body={"items": ["A warm scarf", "A paperback book"]},
            label=f"Set smoke-test wishlist {index + 1}",
        )

    members_data = _expect(
        config.api_url,
        "GET",
        f"/groups/{group_id}/members",
        token=tokens[0],
        label="List smoke-test members",
    )
    refs = member_refs(members_data)
    expected_names = {user["displayName"] for user in users[:5]}
    if not expected_names.issubset(refs):
        raise ScriptError("GET /members did not return all five smoke-test members")
    excluded_name = users[2]["displayName"]
    excluded_ref = refs.get(excluded_name)
    if not isinstance(excluded_ref, str):
        raise ScriptError("GET /members omitted the exclusion target's memberRef")
    _expect(
        config.api_url,
        "PUT",
        f"/groups/{group_id}/exclusions",
        token=tokens[1],
        body={"excludedMemberRefs": [excluded_ref]},
        label="Set smoke-test exclusion",
    )

    draw = _expect(
        config.api_url,
        "POST",
        f"/groups/{group_id}/draw",
        token=tokens[0],
        body={},
        label="Draw smoke-test group",
    )
    draw_report = draw.get("integrityReport")
    if draw.get("status") != "DRAWN" or not isinstance(draw_report, dict):
        raise ScriptError("POST /draw did not return a DRAWN group and integrity report")
    checks = draw_report.get("checks")
    if not isinstance(checks, dict) or any(checks.get(name) is not True for name in INTEGRITY_CHECKS):
        raise ScriptError("POST /draw returned a failed integrity check")
    if set(checks) != set(INTEGRITY_CHECKS):
        raise ScriptError("Integrity response contains unexpected check fields")

    integrity_data = _expect(
        config.api_url,
        "GET",
        f"/groups/{group_id}/integrity",
        token=tokens[1],
        label="Read smoke-test integrity report",
    )
    integrity_report = integrity_data.get("integrityReport")
    if integrity_report != draw_report:
        raise ScriptError("GET /integrity did not match the draw report")

    revealed_recipients: set[str] = set()
    for index, user in enumerate(users[:5]):
        reveal = _expect(
            config.api_url,
            "GET",
            f"/groups/{group_id}/reveal",
            token=tokens[index],
            label=f"Reveal smoke-test member {index + 1}",
        )
        recipient = reveal.get("recipient")
        if not isinstance(recipient, dict):
            raise ScriptError(f"GET /reveal returned no recipient for member {index + 1}")
        recipient_name = recipient.get("displayName")
        if not isinstance(recipient_name, str) or recipient_name not in expected_names:
            raise ScriptError("GET /reveal returned an unknown recipient")
        if recipient_name == user["displayName"]:
            raise ScriptError("Draw assigned a user to themselves")
        if reveal.get("recipientWithdrawn") is not False:
            raise ScriptError("Unexpected withdrawn recipient in fresh smoke group")
        if "recipientSub" in json.dumps(reveal) or "giverSub" in json.dumps(reveal):
            raise ScriptError("GET /reveal exposed a subject identifier")
        revealed_recipients.add(recipient_name)

    if revealed_recipients != expected_names:
        raise ScriptError("Reveals were not a permutation of all five active members")

    print(
        f"Smoke PASS: stack={stage}, users=5, drawVersion={draw.get('drawVersion')}, "
        f"integrityChecks={len(INTEGRITY_CHECKS)}/{len(INTEGRITY_CHECKS)}, "
        f"uniqueRecipients={len(revealed_recipients)}."
    )
    print(f"Smoke group {group_id} is tracked in {state_file.name}; reset with seed.py --reset.")


def main() -> int:
    args = build_parser().parse_args()
    try:
        run(args.stack, args.profile, confirm_prod=args.confirm_prod)
    except ScriptError as exc:
        print(f"smoke_test: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
