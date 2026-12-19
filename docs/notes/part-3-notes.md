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

The P3-02 guardrails remain: use profile `warmwish` and region `ap-south-1`. The dev stack outputs and public frontend configuration are recorded under P3-05/P3-07. Never record credentials or passwords here.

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

**Status:** the template and SAM transform fix are merged to `main` and deployed to the dev stack. The user confirmed the affected teammates gave verbal approval for the GSI projection change; that approval was not recorded as comments on issue #9 or as a formal Part 4 PR review.

- Added `infrastructure/template.yaml` with the Cognito pool/client, three stage-named on-demand DynamoDB tables, a Python 3.12 Lambda, a 14-day log group, scoped IAM, a Cognito JWT-authorized HTTP API, all 21 routes, CORS, and default/join throttles. Production tables enable PITR and are retained on stack deletion; dev tables do not enable PITR.
- The successful dev deployment omits the SAM `Name` property and keeps the OpenAPI `info.title`. CloudFormation continued rejecting the transform when `Name` remained, even after `info.title` was omitted, so the deployed template and source now use this tested combination.
- The template projects `memberStatus` as the only GSI1 `NonKeyAttributes` value because DynamoDB automatically projects base-table key attributes. `INTERFACES.md` §10 and the Part 3 brief still list `groupId` as a projected non-key attribute. Contract issue [#9](https://github.com/vikramkumar988/WarmWish/issues/9) tracks the discrepancy; the affected teammates gave verbal approval before merge, but did not record `ack` comments there. The frozen docs still need an approved contract-change PR before they are edited.
- Validation evidence: AWS SAM CLI `1.175.0`; `sam validate --lint --template-file infrastructure/template.yaml` and `sam build --template-file infrastructure/template.yaml` passed with Python `3.12.10`. Python was run from a temporary NuGet build package. The existing `backend/requirements.txt` resolves successfully.
- Merge evidence: [PR #10](https://github.com/vikramkumar988/WarmWish/pull/10) merged to `main` at `22183884be0155aed82b2a4339329d34d740e92e`; all three CI checks passed on the merged head.
- `samconfig.toml` is ignored to keep guided deployment settings out of Git.

## P3-05 — dev stack

**Status:** dev stack deployed successfully. Production deployment and verification are recorded under M4 below.

- CloudFormation stack `warmwish-dev` reached `CREATE_COMPLETE` in `ap-south-1` on 2026-12-18. The failed changesets before it created no WarmWish resources.
- SAM validation (`sam validate --lint`) and build passed with Python 3.12.10. Deployment required `CAPABILITY_IAM` and `CAPABILITY_NAMED_IAM` because the template creates a named IAM role.
- Dev outputs: API URL `https://damuuhwdec.execute-api.ap-south-1.amazonaws.com/dev`; Cognito pool ID `ap-south-1_tPFf1lRIL`; app client ID `56ts0tvai6ui05ti8q1hlhur1i`; region `ap-south-1`.
- DynamoDB tables: `WarmWishGroups-dev`, `WarmWishMembers-dev`, and `WarmWishAssignments-dev`. Lambda: `WarmWish-dev`. Log group: `/aws/lambda/WarmWish-dev`.
- The API Gateway HTTP API resource has no explicit SAM `Name` to avoid the CloudFormation transform conflict; the OpenAPI title remains `WarmWish-dev`.
- A live unauthenticated `GET /groups` returns HTTP `401 Unauthorized`, as expected for the JWT-protected endpoint. On 2026-12-19, the owner confirmed production Cognito sign-in persists after a page refresh and `/groups` loads without an API error, completing X-02.
- The dev stack now allows the exact Amplify origin through the `AmplifyOrigin` parameter. Production remains for the production-release task after the M3 gate.

## P3-06 — Amplify Hosting

**Status:** the active Git-connected Gen 3 app is deployed successfully in `ap-south-1`; the production SPA fallback and Cognito session persistence after refresh are verified.

- `amplify.yml` configures classic Amplify Hosting for the `frontend/` monorepo app with `npm ci`, `npm run build`, and `dist`; `scripts/amplify-custom-rules.json` contains its SPA rewrite. The connected Gen 3 app uses the repository-root `amplify.jsonc` with the same build settings and `spa_fallback: /index.html`.
- Local frontend checks passed: `npm run lint` and `npm run build`.
- The first connected Gen 3 app in `eu-north-1` had root directory `./` and build command `npm install`; deployment `62sgh1qqbl` failed because the repo root has no `package.json`. The owner created a new app `warmwish-web-ap-south` in `ap-south-1`, with the frontend root/build settings and production deployment `pnd9kjrbwg` succeeded on `main`.
- Live app URL: `https://warmwish-web-ap-south.amplify.app`. Root returns HTTP 200 with the WarmWish HTML. Before the new config, a direct GET to `/groups` returned HTTP 404. After moving `amplify.jsonc` to the repository root, PR preview deployment `vcmqyhba88` succeeded and both its deployment URL and PR alias return HTTP 200 with `index.html` at `/groups`.
- Amplify environment variables are now enabled for both `production` and `preview`; the production bundle contains the API URL and Cognito pool/client ids. The owner confirmed sign-in survives refresh and the Groups page loads normally.
- The duplicate Gen 3 app `warmwish` in `eu-north-1` was deleted after its preview build failed. Keep `warmwish-web-ap-south` as the repo-connected app; its preview passed.
- A second duplicate Gen 3 app named `warmwish` in `ap-south-1` was also deleted after it continued to emit failed preview checks. The intended app remains `warmwish-web-ap-south`.
- The dev API was redeployed with `AmplifyOrigin=https://warmwish-web-ap-south.amplify.app`. CORS preflight from that origin returns HTTP 204 and includes the exact allowed origin, methods, and authorization/content-type headers.
- Gen 3 uses the repository-root `amplify.jsonc` and the app's configured build settings. The two configurations are retained so the project supports the connected Gen 3 app and the planned classic Hosting setup. PR #15 is merged; production now serves the SPA fallback on direct `/groups` requests.

## P3-07 — frontend values and test users

**Status:** frontend values, three confirmed test users, and Amplify URL are published. Production values are configured, and X-02 is verified.

```text
VITE_API_URL=https://damuuhwdec.execute-api.ap-south-1.amazonaws.com/dev
VITE_COGNITO_USER_POOL_ID=ap-south-1_tPFf1lRIL
VITE_COGNITO_CLIENT_ID=56ts0tvai6ui05ti8q1hlhur1i
VITE_AWS_REGION=ap-south-1
VITE_USE_MOCK=false
```

These are public frontend configuration values, not credentials. They are configured on the deployed Amplify app.

Confirmed dev test users in Cognito (`ap-south-1_tPFf1lRIL`, status `CONFIRMED`):

- `po22rqpg@gmail.com`
- `bvshreekeshav@gmail.com`
- `abhaykrabc1@gmail.com`

Cognito sent each user an invitation email. The emailed password was made permanent immediately for the app's current sign-in flow; no passwords are stored here or in Git. The user confirmed sign-in works at the Amplify URL.

## P3-08/P3-09 — M2 seed and smoke scripts

**Status:** P3-08 and P3-09 are implemented and run on dev. X-03 passed after P4-04..06 merged and deployed.

- Added `scripts/m2_common.py`, `scripts/seed.py`, and `scripts/smoke_test.py`. Both commands require `--stack dev|prod`; production also requires `--confirm-prod`.
- `seed.py` reads stack outputs from CloudFormation, creates six confirmed Cognito demo users with email delivery suppressed, then uses the authenticated public API to create an OPEN six-member group, populate wishlists, and add a directed exclusion. It never writes seed records directly to DynamoDB.
- Generated demo usernames/passwords are stored only in the git-ignored local file `.warmwish-dev-demo.json`; no credentials were added to Git. `--reset` deletes only recorded group rows (using Query by `groupId`) and those generated Cognito users.
- Dev seed run succeeded on 2026-12-19. It created OPEN group `2a384bbc511c8eb7` with six active users. The dev stack is `UPDATE_COMPLETE` in `ap-south-1`.
- `smoke_test.py` creates a separate five-user group through the API, sets wishlists and one exclusion, draws, verifies all six integrity checks, reads the integrity endpoint, and confirms each reveal is a private, non-self assignment and that recipients form a permutation.
- Offline verification: Python 3.12 `py_compile` passed for the scripts; `python -m unittest discover -s scripts/tests -v` passed all 12 tests, including mocked seed and five-user smoke flows. CI now runs these offline tests.
- Cross-part M2 checks on 2026-12-19: the merged P1 frontend passes `npm run lint` and `npm run build`; P4's handler branch passes 18 draw/reveal tests and the full backend suite (129 passed).
- Merge evidence: P4 draw/reveal PR #22 and P3 seed/smoke PR #23 merged to `main` on 2026-12-19.
- Deployment: `sam validate --lint --template-file infrastructure/template.yaml` and `sam build --template-file infrastructure/template.yaml` passed with Python 3.12.10. The reviewed `main` template/code was deployed to `warmwish-dev` with `Stage=dev`, `AmplifyOrigin=https://warmwish-web-ap-south.amplify.app`, region `ap-south-1`; CloudFormation confirmed `UPDATE_COMPLETE` and the Lambda/API were updated. SAM printed successful stack outputs but exited nonzero while writing optional telemetry metadata to the restricted Windows profile; the independent CloudFormation status check confirmed the deployment completed.
- Live verification: `python scripts/smoke_test.py --stack dev --profile warmwish` passed on 2026-12-19: five users completed create → join → wishlist/exclusion → draw → integrity → reveal; all 6 integrity checks passed and the 5 revealed recipients were unique. Smoke group `7870cf32fa595481` is tracked in the local ignored `.warmwish-dev-demo.json`. Reset demo groups/users only with `python scripts/seed.py --stack dev --profile warmwish --reset`.

## P3-10 — M3 security suite

**Status:** Implemented and verified against the `warmwish-dev` stack in `ap-south-1`.

- Added `scripts/security/run_security_suite.py` with offline manifest/privacy tests in `scripts/tests/test_p3_security.py`. It refuses to run against production, uses only the ignored local `.warmwish-dev-demo.json`, and does not print credentials, tokens, invite codes, or assignments.
- The live suite passed **128 assertions across 21 routes**. It checked unauthenticated, malformed, and Cognito-signed expired ID tokens; outsider and withdrawn-member access; wishlist/exclusion and member-list privacy; path/query/body identity tampering; own-recipient reveal; organizer-only actions; no assignment-list route; foreign-origin CORS; join throttling; and Lambda log privacy.
- Two global routes (`POST /groups`, `GET /groups`) require authentication but are not group-scoped. The 404 checks cover the 19 group-scoped routes; a valid invite allows joining, and a withdrawn user attempting to rejoin receives `409 ALREADY_MEMBER` per contract.
- Expiry testing temporarily creates a five-minute Cognito dev app client, adds its ID to the dev API JWT audience, waits for a genuine signed ID token to expire, and verifies HTTP 401 on every route. A `finally` block restores the original audience and deletes the temporary client. Post-run AWS checks confirmed the only app client is `WarmWish-dev-web` and the authorizer audience contains only the stack's original client ID.
- The Lambda log scan found no generated ID tokens, subject IDs, invite codes, synthetic wishlist marker, demo usernames, or assignment-field names.
- Verification on 2026-12-19: the live dev suite passed with 128 assertions; `python -m unittest discover -s scripts/tests -v` passed all 15 tests; backend `pytest -q` passed all 181 tests; frontend lint/build passed. P3-11 observability changes and the combined M3 checkpoint will be recorded with their own task PR.

## P3-11 — M3 alarms and Logs Insights query

**Status:** Deployed and verified on the `warmwish-dev` stack in `ap-south-1`; no production resources were changed.

- Added Lambda `Errors` and `Throttles` alarms with one-minute sums, threshold greater than zero, and missing data treated as nonbreaching.
- Added the saved Logs Insights query `WarmWish-dev-recent-requests`, scoped to `/aws/lambda/WarmWish-dev`, with request ID, route, status, duration, and stable error code fields; sorted newest-first, limit 20.
- `sam validate --lint` and `sam build` passed. The dev-only SAM deploy completed with CloudFormation `UPDATE_COMPLETE`.
- The security suite's join burst triggered the throttle alarm as expected. After the burst, an authenticated read-only `GET /groups` produced a zero-throttle datapoint; both alarms returned to **OK**. The errors alarm remained **OK**.
- AWS verification confirmed the saved query exists, the stack is healthy, and the dev Cognito/API test configuration was restored. No AWS console clicks are needed for this task.
- P3-10 live security evidence is recorded in the parent branch; this task index records X-04 after both P3-10 and P3-11 checks.

## M4 release verification (2026-12-19)

### P3-13 — production deployment and verification

- Production SAM stack `warmwish-prod` is deployed in `ap-south-1`; the production API is `https://fbwhwqxbki.execute-api.ap-south-1.amazonaws.com/prod`. Amplify production environment uses the production API and Cognito pool/client with `VITE_USE_MOCK=false`.
- The connected Amplify Gen 3 app is `warmwish-web-ap-south` at `https://warmwish-web-ap-south.amplify.app`. The successful production deployment after the SPA configuration fix was `jn3xf0c5lm`.
- The app now uses repository-root `amplify.jsonc`: build commands run under `frontend/`, output is `frontend/dist`, and client-side routes fall back to `/index.html`. Before fixing the app root, direct requests to nested routes returned 404; after deploy, `/`, `/auth`, `/join?token=...`, `/groups`, and `/groups/demo/reveal` each returned HTTP 200.
- The production five-user API smoke test passed previously: create → join → wishlist/exclusion → draw → integrity → reveal; all six integrity checks passed and the five revealed recipients were unique. Credentials and generated demo state remain in ignored local files.
- AWS Amplify's Gen 3 app configuration and SPA fallback behavior are documented in [the Amplify build specification](https://docs.aws.amazon.com/amplify/latest/userguide/yml-specification-syntax.html).

### P1-19 and P3-17 — production browser verification

- A fresh browser profile signed in to production. The Groups page showed two groups without a visible API error. A hard refresh preserved the Cognito session and loaded the list again; a seeded group dashboard also loaded after hard refresh.
- Production frontend screenshots are in `screenshots/ui/`: landing desktop, landing mobile, and signed-in groups page. They contain no credentials or assignment details.
- Public repository: `https://github.com/vikramkumar988/WarmWish`; public web URL: `https://warmwish-web-ap-south.amplify.app`.

### P3-14, P3-15, P3-16, and P3-18 — delivery artifacts

- Added [`docs/api-documentation.md`](../api-documentation.md), a route overview and examples linked to the frozen `INTERFACES.md` contract.
- Replaced the empty README with project overview, features, architecture diagram, AWS services, data model, setup, tests, deployment, screenshots, security, contribution lanes, and the tools reported in each part's notes. P3-15 remains open until the actual demo recording URL is added, as required by the project README checklist.
- Added [`docs/demo-script.md`](../demo-script.md), with a timed run of show under three minutes and a safe recording checklist. The actual recording and upload are still pending.
- P3-16 remains open. The repository has product screenshots, but the task requires AWS console proof screenshots (deployed stack, Cognito, API, logs/data, alarms). These must be captured by the account owner in the AWS console; no console screenshots have been claimed or fabricated here.

### Local and live-test limits

- Fresh local verification in this workspace on 2026-12-19: `backend/.venv/Scripts/python.exe -m pytest -q` passed **188 tests**; `python -m unittest discover -s scripts/tests -v` passed **15 tests**; `npm run lint` and `npm run build` passed; `sam validate --lint --template-file infrastructure/template.yaml` and `sam build --template-file infrastructure/template.yaml` passed. SAM build uses the backend virtual environment's Python 3.12 on PATH.
- Production web-route and browser-refresh checks passed. The local `warmwish` profile is valid (Python STS preflight returned the expected IAM ARN). Fixed `backend/tests/conftest.py` so Moto's dummy credentials are used only offline; live mode now uses the named AWS profile.
- Post-fix live dev E2E verification passed on 2026-12-19: all **6 scenarios passed** in 107.51 seconds via `pytest tests/e2e -v --tb=short`, using the local ignored `.warmwish-dev-demo.json` for dev endpoint, Cognito configuration, and six test accounts. No credentials were added to Git. Together with P4's offline E2E/regression report in `part-4-notes.md`, the five-user production smoke above, and P3-10's live dev security run (128 assertions across 21 routes), the test evidence covers dev live E2E, production smoke, and security.
- P2-14 was implemented in merged PR #32 (`f85ce93`). Its regression test, `test_error_response_sanitizes_request_id_and_never_echoes_private_input`, checks request-ID sanitization and confirms wishlist, invite-code, and assignment values are absent from the error response and captured logs. Part 3's master status index now marks P2-14 complete; Part 2 still needs to sync its own checkbox under the file-ownership rules.
- Remaining M4 gates: README demo recording URL, AWS proof screenshots, team feature-freeze checkpoint X-05, and fresh-browser team rehearsal X-07.
