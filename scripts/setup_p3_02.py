#!/usr/bin/env python3
"""P3-02 — billing alert, ap-south-1 CLI profile, MFA check.

Creates nothing except a local CLI profile stub (region + output, no keys)
and, once that profile can call AWS, one monthly cost budget.

Billing budgets are an account-global API and must be called in us-east-1.
Every WarmWish resource still lives in ap-south-1 (D-58).

Usage (from the repo root, after `aws configure --profile warmwish`):

    python scripts/setup_p3_02.py --email you@example.com

Never pass access keys, passwords, or MFA seeds on the command line.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

PROFILE = "warmwish"
RESOURCE_REGION = "ap-south-1"
BILLING_REGION = "us-east-1"
BUDGET_NAME = "warmwish-monthly"
DEFAULT_LIMIT_USD = "5"


def aws_config_path() -> Path:
    return Path.home() / ".aws" / "config"


def ensure_profile_region() -> str:
    """Write region and output for [profile warmwish]. Never touches credentials."""
    path = aws_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    header = f"[profile {PROFILE}]"
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if line.strip() == header), None)

    if start is None:
        block = ["", header, f"region = {RESOURCE_REGION}", "output = json", ""]
        if text and not text.endswith("\n"):
            text += "\n"
        path.write_text(text + "\n".join(block).lstrip("\n") + "\n", encoding="utf-8")
        return "created"

    end = next(
        (i for i in range(start + 1, len(lines)) if lines[i].strip().startswith("[")),
        len(lines),
    )
    body = lines[start + 1 : end]
    keys = {}
    for line in body:
        if "=" in line and not line.strip().startswith("#"):
            key, value = line.split("=", 1)
            keys[key.strip()] = value.strip()
    keys["region"] = RESOURCE_REGION
    keys["output"] = keys.get("output") or "json"
    new_body = [f"{key} = {value}" for key, value in keys.items()]
    lines[start + 1 : end] = new_body
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return "updated"


def run_aws(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [aws_executable(), "--profile", PROFILE, *args],
        check=False,
        capture_output=True,
        text=True,
    )


def aws_executable() -> str:
    found = shutil.which("aws")
    if found:
        return found
    windows_default = Path(r"C:\Program Files\Amazon\AWSCLIV2\aws.exe")
    if windows_default.exists():
        return str(windows_default)
    sys.exit(
        "AWS CLI is not on PATH. Install AWS CLI v2, open a new terminal, "
        "then run this script again."
    )


def caller_identity() -> dict:
    result = run_aws(["sts", "get-caller-identity", "--output", "json"])
    if result.returncode != 0:
        sys.exit(
            "Profile 'warmwish' has no working credentials yet.\n"
            "On this machine only, run:  aws configure --profile warmwish\n"
            "Use an IAM user access key (not root). Region: ap-south-1. Output: json.\n"
            "Do not paste the keys into Git, Issues, or chat.\n\n"
            + (result.stderr or result.stdout or "").strip()
        )
    return json.loads(result.stdout)


def mfa_report(identity: dict) -> list[str]:
    arn = identity.get("Arn", "")
    notes: list[str] = []
    if arn.endswith(":root") or ":root" in arn:
        notes.append(
            "BLOCKED: this profile is the root user. Enable root MFA in the console, "
            "create an IAM admin user with its own MFA, then run `aws configure --profile warmwish` "
            "with that user's access key. Do not keep using root."
        )
        return notes

    summary = run_aws(["iam", "get-account-summary", "--output", "json"])
    if summary.returncode == 0:
        enabled = json.loads(summary.stdout).get("SummaryMap", {}).get("AccountMFAEnabled")
        notes.append(
            "Root account MFA: enabled."
            if enabled == 1
            else "Root account MFA: NOT enabled. Sign in as root → Security credentials → Assign MFA device."
        )
    else:
        notes.append(
            "Could not read account MFA summary (needs iam:GetAccountSummary). "
            "Confirm root MFA in the billing console before creating resources."
        )

    user_name = arn.split("/")[-1] if "/" in arn else ""
    devices = run_aws(["iam", "list-mfa-devices", "--user-name", user_name, "--output", "json"])
    if devices.returncode != 0:
        notes.append("Could not list MFA devices for this IAM user. Enable MFA before daily use.")
        return notes
    listed = json.loads(devices.stdout).get("MFADevices", [])
    if listed:
        notes.append(f"IAM user MFA: enabled ({len(listed)} device).")
    else:
        notes.append(
            f"IAM user '{user_name}' has no MFA device. "
            "IAM → Users → Security credentials → Assign MFA device, then sign in with it."
        )
    return notes


def budget_exists(account_id: str) -> bool:
    result = run_aws(
        [
            "budgets",
            "describe-budget",
            "--account-id",
            account_id,
            "--budget-name",
            BUDGET_NAME,
            "--region",
            BILLING_REGION,
            "--output",
            "json",
        ]
    )
    if result.returncode == 0:
        return True
    detail = (result.stderr or "") + (result.stdout or "")
    if "NotFound" in detail or "not found" in detail.lower():
        return False
    sys.exit("Could not read the billing budget:\n" + detail.strip())


def create_budget(account_id: str, email: str, limit_usd: str) -> str:
    budget = {
        "BudgetName": BUDGET_NAME,
        "BudgetLimit": {"Amount": limit_usd, "Unit": "USD"},
        "TimeUnit": "MONTHLY",
        "BudgetType": "COST",
    }
    notifications = [
        ("ACTUAL", 80),
        ("ACTUAL", 100),
        ("FORECASTED", 100),
    ]
    subscribers = [{"SubscriptionType": "EMAIL", "Address": email}]
    with_notifications = [
        {
            "Notification": {
                "NotificationType": kind,
                "ComparisonOperator": "GREATER_THAN",
                "Threshold": threshold,
                "ThresholdType": "PERCENTAGE",
                "NotificationState": "ALARM",
            },
            "Subscribers": subscribers,
        }
        for kind, threshold in notifications
    ]
    result = run_aws(
        [
            "budgets",
            "create-budget",
            "--account-id",
            account_id,
            "--budget",
            json.dumps(budget),
            "--notifications-with-subscribers",
            json.dumps(with_notifications),
            "--region",
            BILLING_REGION,
        ]
    )
    if result.returncode != 0:
        sys.exit("Failed to create the billing budget:\n" + (result.stderr or result.stdout))
    return (
        f"Created budget '{BUDGET_NAME}': ${limit_usd} USD / month, "
        f"email {email} at 80% actual, 100% actual, and 100% forecast. "
        f"(Budgets API region {BILLING_REGION}; resources stay in {RESOURCE_REGION}.)"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="WarmWish P3-02 account baseline")
    parser.add_argument("--email", required=True, help="Address that receives the budget alerts")
    parser.add_argument(
        "--limit-usd",
        default=DEFAULT_LIMIT_USD,
        help=f"Monthly cost budget in USD (default {DEFAULT_LIMIT_USD})",
    )
    args = parser.parse_args()
    if "@" not in args.email or args.email.startswith("@") or args.email.endswith("@"):
        sys.exit("--email must be a real address. It is stored only in AWS Budgets, not in Git.")

    aws_executable()
    action = ensure_profile_region()
    print(f"CLI profile '{PROFILE}': {action}, region {RESOURCE_REGION}.")
    print("Credentials file was not read or written.")

    identity = caller_identity()
    account_id = identity["Account"]
    print(f"Caller account {account_id}.")
    print(f"Caller ARN: {identity.get('Arn', '(unknown)')}")

    blocked = False
    for line in mfa_report(identity):
        print(line)
        if line.startswith("BLOCKED:"):
            blocked = True
    if blocked:
        sys.exit(1)

    if budget_exists(account_id):
        print(f"Budget '{BUDGET_NAME}' already exists. No change made.")
    else:
        print(create_budget(account_id, args.email, args.limit_usd))

    print(
        "Also turn on Billing preferences → Receive Billing Alerts in the console "
        "(needed before any CloudWatch billing alarm). Confirm the alert email."
    )
    print(
        "Next check, from a new terminal: "
        "aws sts get-caller-identity --profile warmwish --region ap-south-1"
    )


if __name__ == "__main__":
    main()
