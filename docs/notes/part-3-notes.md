# Part 3 notes

Evidence for Part 3 tasks. No access keys, passwords, invite codes, or tokens belong in this file.

## AI tools used

- Cursor (Grok) — P3-02 setup script and this note.
- Codex (OpenAI) — P3-02 setup guidance and verification.

## P3-01 — repository, docs, skeleton, labels

**Status:** complete, confirmed by the project owner on 2026-12-18. Repository remote: `https://github.com/vikramkumar988/WarmWish`.

## P3-02 — billing alert, `ap-south-1`, CLI profile, MFA

**Status:** complete. AWS account setup and the local verification script both succeeded on 2026-12-18.

**What this task is (D-58):** a monthly cost budget with an email alert must exist before any WarmWish resource (Cognito, DynamoDB, Lambda, API, Amplify) is created. Region for those resources is `ap-south-1`. Daily CLI use is profile `warmwish`, never the root user.

### Already prepared in the repo

- `scripts/setup_p3_02.py` — writes only `region = ap-south-1` and `output = json` on profile `warmwish` (it does not read or write the credentials file). When the profile can call AWS, it creates budget `warmwish-monthly` (default **$5 USD / month**) and emails at 80% actual, 100% actual, and 100% forecast. The Budgets API is account-global, so that one call uses `us-east-1`. Resources stay in `ap-south-1`.

### Account owner steps (this machine)

1. Install [AWS CLI v2](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) if `aws --version` fails. Open a new terminal afterwards.
2. Root user, AWS console: **Security credentials → Assign MFA device** (virtual authenticator). Do not use root for daily work after this.
3. Create an IAM admin user (or IAM Identity Center user) with its **own** MFA. Create an access key for that user only.
4. In a terminal, run `aws configure --profile warmwish`. Region: `ap-south-1`. Output: `json`. Keys stay in `~/.aws/credentials` on this machine.
5. From the repo root:

```text
python scripts/setup_p3_02.py --email <alert-address>
```

6. In the billing console, enable **Receive Billing Alerts** and confirm the budget email.
7. Check:

```text
aws sts get-caller-identity --profile warmwish --region ap-south-1
```

Paste the command output here (account id and ARN only — never the keys) and tick P3-02 in `docs/parts/part-3-aws-security-delivery.md` only after that output shows a non-root user.

### Evidence

Checked on this machine on 2026-12-18:

- `aws sts get-caller-identity --profile warmwish --region ap-south-1` succeeded. Account: `710435897169`; caller ARN: `arn:aws:iam::710435897169:user/warmwish-admin` (non-root).
- The setup script reported root account MFA enabled and one MFA device on IAM user `warmwish-admin`.
- The `warmwish` CLI profile uses `ap-south-1` and JSON output.
- `py scripts/setup_p3_02.py --email vikramkr988@gmail.com` created budget `warmwish-monthly`: $5 USD/month; email alerts at 80% actual, 100% actual, and 100% forecast. Budgets API region: `us-east-1`.
- Account owner confirmed **Billing preferences → CloudWatch billing alerts** enabled in the AWS console.
- No access keys, secrets, or passwords are recorded here.

### What the other parts need

Nothing from P3-02 except: do not deploy, and do not create AWS resources. Profile name will be `warmwish`. Region will be `ap-south-1`. `VITE_*` values do not exist until P3-07.

## P3-03 — CI

**Status:** all CI jobs passed on PR #5 (`part-3/p3-03-ci`, head `6dfd1c3`); PR #5 is merged into `main` at `0ec1450`.

- `.github/workflows/ci.yml` runs the backend pytest suite, frontend `npm ci`/build/lint, Gitleaks, and the `Scan(` / `dangerouslySetInnerHTML` source checks on pull requests to `main` and pushes to `main`.
- Local frontend verification passed after `npm ci`: `npm run lint` and `npm run build`; npm reported zero vulnerabilities.
- Local `git diff --check` passed and the two forbidden-source searches returned no matches.
- The backend test run previously reached 51 passed / 1 failed; the remaining generic 500 error message was corrected. The local Python 3.12 installation referenced by `backend/.venv` has since disappeared, so the final backend suite was verified in GitHub Actions.
- PR #5's first run passed backend tests and frontend build/lint. Gitleaks stopped because it now requires `GITHUB_TOKEN` for pull-request scans; it reported no secret finding. The workflow was updated with the token, required PR permission, full-history checkout, and current Node 24-compatible action versions.
- The rerun passed all three jobs: Backend tests, Frontend build and lint, and Secret and source checks. [PR #5](https://github.com/vikramkumar988/WarmWish/pull/5).
- After a mock-mode identity and privacy fix, CI passed all three jobs again on commit `182773d`.
- The expanded local mock smoke flow now covers a forced `DRAW_CONFLICT` and retry, four-user draw/reveal, post-reveal withdrawal, `recipientWithdrawn`, organizer-only rescue tasks, resolution, completion, and withdrawn-member access/rejoin checks. Frontend lint and production build pass.
- After the P1-03 mock scenarios were completed, the latest CI run passed all three jobs on commit `6dfd1c3`; PR #5 was merged into `main` at `0ec1450`.
- The M0 implementation tasks are merged. The user confirmed on 2026-12-18 that all four contributors read the docs, raised any vetoes, and accepted the ownership table; X-01 is recorded complete in `task.md`.

## P3-04 — SAM template

**Status:** complete. The template was merged to `main` in PR #10 after `sam validate --lint`, `sam build`, and CI passed. The user confirmed the affected teammates gave verbal approval for the GSI projection change; that approval was not recorded as comments on issue #9 or as a formal Part 4 PR review.

- Added `infrastructure/template.yaml` with the Cognito pool/client, three stage-named on-demand DynamoDB tables, a Python 3.12 Lambda, a 14-day log group, scoped IAM, a Cognito JWT-authorized HTTP API, all 21 routes, CORS, and default/join throttles. Production tables enable PITR and are retained on stack deletion; dev tables do not enable PITR.
- The template projects `memberStatus` as the only GSI1 `NonKeyAttributes` value because DynamoDB automatically projects base-table key attributes. `INTERFACES.md` §10 and the Part 3 brief still list `groupId` as a projected non-key attribute. Contract issue [#9](https://github.com/vikramkumar988/WarmWish/issues/9) tracks the discrepancy; the affected teammates gave verbal approval before merge, but did not record `ack` comments there. The frozen docs still need an approved contract-change PR before they are edited.
- Validation evidence: AWS SAM CLI `1.175.0`; `sam validate --lint --template-file infrastructure/template.yaml` passed and `sam build --template-file infrastructure/template.yaml` passed with Python `3.12.10`. Python was run from a temporary NuGet build package. The existing `backend/requirements.txt` resolves successfully.
- Merge evidence: [PR #10](https://github.com/vikramkumar988/WarmWish/pull/10) merged to `main` at `22183884be0155aed82b2a4339329d34d740e92e`; all three CI checks passed on the merged head.
- `samconfig.toml` is ignored to keep guided deployment settings out of Git.

## P3-06 — Amplify Hosting

**Status:** build configuration and SPA rewrite rule are prepared; the Amplify app cannot yet be connected to GitHub until the account owner authorizes the Amplify GitHub App in AWS.

- Added root `amplify.yml` for the `frontend/` Vite monorepo app and `scripts/amplify-custom-rules.json` for React Router's `index.html` 200 rewrite.
- No GitHub token is stored in the repository or sent through chat. The AWS console GitHub authorization step is pending.
