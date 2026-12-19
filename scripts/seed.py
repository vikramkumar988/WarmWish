#!/usr/bin/env python3
"""P3-08 — create six confirmed demo users and an OPEN group through the API."""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone

from m2_common import (
    REGION,
    ScriptError,
    add_group_to_state,
    api_request,
    create_confirmed_demo_user,
    get_id_token,
    load_stack_config,
    new_session,
    reset_demo,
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
    parser.add_argument(
        "--reset",
        action="store_true",
        help="delete only the users and group IDs recorded by this script for this stack",
    )
    return parser


def run(stage: str, profile: str, *, confirm_prod: bool = False, reset: bool = False) -> None:
    if stage == "prod" and not confirm_prod:
        raise ScriptError("production requires both --stack prod and --confirm-prod")
    session = new_session(profile)
    config = load_stack_config(session, stage)
    local_state = state_path(stage)

    if reset:
        reset_demo(session, config, local_state)
        print(f"Removed only the recorded {stage} demo groups and Cognito users.")
        return
    if local_state.exists():
        raise ScriptError(
            f"{local_state.name} already exists; use --reset before creating another demo set"
        )

    state = {
        "stack": stage,
        "userPoolId": config.user_pool_id,
        "userPoolClientId": config.user_pool_client_id,
        "apiUrl": config.api_url,
        "createdAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "users": [],
        "groupIds": [],
    }
    write_state(local_state, state)
    cognito = session.client("cognito-idp", region_name=REGION)

    for ordinal in range(1, 7):
        user = create_confirmed_demo_user(
            cognito,
            pool_id=config.user_pool_id,
            stage=stage,
            ordinal=ordinal,
        )
        state["users"].append(user)
        write_state(local_state, state)

    tokens = [get_id_token(cognito, config, user) for user in state["users"]]
    group_name = f"WarmWish {stage.upper()} Demo {datetime.now(timezone.utc):%Y%m%d-%H%M}"
    status, data = api_request(
        config.api_url,
        "POST",
        "/groups",
        token=tokens[0],
        body={
            "groupName": group_name,
            "budgetMin": 200,
            "budgetMax": 1000,
            "displayName": state["users"][0]["displayName"],
        },
    )
    data = require_success(status, 201, data, "Create seed group")
    group = data.get("group")
    invite_token = data.get("inviteToken")
    if not isinstance(group, dict) or not isinstance(group.get("groupId"), str):
        raise ScriptError("POST /groups did not return a group ID")
    group_id = group["groupId"]
    add_group_to_state(state, group_id, local_state)
    if not isinstance(invite_token, str) or invite_token.count(".") != 1:
        raise ScriptError("POST /groups did not return a valid invite token")
    token_group_id, invite_code = invite_token.split(".", 1)
    if token_group_id != group_id or not invite_code:
        raise ScriptError("POST /groups returned a mismatched invite token")

    for index in range(1, 6):
        status, joined = api_request(
            config.api_url,
            "POST",
            f"/groups/{group_id}/join",
            token=tokens[index],
            body={"inviteCode": invite_code, "displayName": state["users"][index]["displayName"]},
        )
        require_success(status, 200, joined, f"Join seed member {index + 1}")

    for index, user in enumerate(state["users"]):
        status, _ = api_request(
            config.api_url,
            "PUT",
            f"/groups/{group_id}/wishlist",
            token=tokens[index],
            body={"items": ["A warm scarf", "A paperback book", "Tea"]},
        )
        require_success(status, 200, {}, f"Set wishlist for seed member {index + 1}")

    status, member_data = api_request(
        config.api_url,
        "GET",
        f"/groups/{group_id}/members",
        token=tokens[0],
    )
    require_success(status, 200, member_data, "List seed group members")
    refs = {
        member.get("displayName"): member.get("memberRef")
        for member in member_data.get("members", [])
        if isinstance(member, dict)
    }
    from_name = state["users"][1]["displayName"]
    excluded_name = state["users"][2]["displayName"]
    excluded_ref = refs.get(excluded_name)
    if not isinstance(excluded_ref, str) or from_name not in refs:
        raise ScriptError("GET /members omitted a demo member reference")
    status, _ = api_request(
        config.api_url,
        "PUT",
        f"/groups/{group_id}/exclusions",
        token=tokens[1],
        body={"excludedMemberRefs": [excluded_ref]},
    )
    require_success(status, 200, {}, "Set seed exclusion pair")

    status, group_data = api_request(
        config.api_url,
        "GET",
        f"/groups/{group_id}",
        token=tokens[0],
    )
    require_success(status, 200, group_data, "Verify seed group")
    if group_data.get("status") != "OPEN" or group_data.get("memberCount") != 6:
        raise ScriptError("Seed group did not remain OPEN with six active members")

    state["seedGroupId"] = group_id
    write_state(local_state, state)
    print(f"Seeded {stage}: six confirmed demo users and OPEN group {group_id}.")
    print(f"Local usernames/passwords are stored only in the ignored file {local_state.name}.")
    print(f"Next: python scripts/smoke_test.py --stack {stage} --profile {profile}")
    print(f"Reset: python scripts/seed.py --stack {stage} --profile {profile} --reset")


def main() -> int:
    args = build_parser().parse_args()
    try:
        run(args.stack, args.profile, confirm_prod=args.confirm_prod, reset=args.reset)
    except ScriptError as exc:
        print(f"seed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
