# Part 3 — AWS, security, delivery

**Mission:** get the shared repo and docs merged first so all four agents share one context; then make the whole system deployable, reproducible, secure and provable; finally deliver everything the judges read (README, screenshots, demo plan).

## 0. Read first
`AGENTS.md` → `docs/CONTEXT.md` → `DECISIONS.md` → `architecture.md` → `INTERFACES.md` (§10, §13 are yours) → `AGENT_RULES.md` → this file.
Decisions that govern you: D-07, D-09, D-18, D-20, D-35–D-40, D-47, D-54–D-61, D-58, D-66.

## 1. Ownership
- **You own:** `infrastructure/**`, `.github/**`, `scripts/**`, `amplify.yml`, `.gitignore`, `README.md`, `screenshots/**`, `docs/api-documentation.md`, `task.md`, `roadmap.md`, `AGENTS.md`, security tests.
- **You are the integrator:** you merge the frozen docs, merge PRs during M0–M1 after CI is green, and apply approved contract changes to `INTERFACES.md`/`DECISIONS.md` (D-55, D-61).
- **Only you deploy** or change AWS resources. Others have read access to outputs you publish in `docs/notes/part-3-notes.md`.
- **You must not edit** `frontend/**` or `backend/**` code. Defects → Issues `needs-p1/p2/p4` with reproduction.

## 2. Step 0 — do this before anything else (unblocks everyone)
1. Create the **public** GitHub repo `warmwish-aws-winter-hacks` (add a licence: MIT).
2. Add the docs from this planning set (`AGENTS.md`, `task.md`, `roadmap.md`, `WORK_SPLIT.md`, `docs/**`), empty folder skeleton with `.gitkeep` (`frontend/`, `backend/handlers`, `backend/services`, `backend/tests/{api,matching,draw,e2e}`, `infrastructure/`, `scripts/`, `screenshots/`, `docs/notes/`), and a `.gitignore` covering: `node_modules/`, `dist/`, `.env*`, `.aws-sam/`, `__pycache__/`, `.pytest_cache/`, `venv/`, `.venv/`, `samconfig.toml` if it contains non-public values, `*.pem`, `.DS_Store`.
3. Commit to `main`; tell the other three to clone/pull. Create the four starting branches or worktrees (see `AGENT_RULES.md` §3).
4. Create empty notes files `docs/notes/part-{1..4}-notes.md` and GitHub labels: `needs-p1..p4`, `blocked-by-p1..p4`, `contract-change`.

## 3. AWS setup (beginner-safe order)
1. **Root account:** enable MFA. Create an admin IAM Identity Center user (or IAM user with MFA) for daily use; never use root afterwards.
2. **Billing alert before any resource** (D-58): AWS Budgets monthly cost budget with an email alert at a small threshold; enable billing alerts.
3. Region **`ap-south-1`** everywhere. `aws configure --profile warmwish` (access keys only on your machine, never in Git).
4. Install SAM CLI; verify `sam --version`, `aws sts get-caller-identity --profile warmwish`.

## 4. `infrastructure/template.yaml` requirements
Parameter `Stage` (`dev|prod`). Resources and settings:

| Resource | Requirements |
|---|---|
| Cognito User Pool | Email as username, auto-verify email, required attributes `email` + `name`, password policy (min 8, upper/lower/number), email verification code (D-20) |
| User Pool Client | No secret; flows `ALLOW_USER_SRP_AUTH`, `ALLOW_REFRESH_TOKEN_AUTH`, plus `ALLOW_ADMIN_USER_PASSWORD_AUTH` (callable only with AWS credentials; used by seed, smoke, security and E2E scripts to obtain ID tokens); token validity: ID 1 h, refresh 30 d |
| DynamoDB ×3 | Exactly the schema in `INTERFACES.md` §10; on-demand; GSI1 with `INCLUDE` projection (`groupId`, `memberStatus`); PITR on `prod` only; names = `WarmWishGroups` etc. for prod and `…-dev` for dev (D-09) |
| Lambda | Python 3.12, 256 MB, 10 s timeout, handler `app.lambda_handler`, `CodeUri: ../backend/`, env vars per §13 |
| Log group | Explicit, **14-day retention** (D-35) |
| HTTP API | Cognito JWT authorizer: issuer `https://cognito-idp.ap-south-1.amazonaws.com/<poolId>`, audience = app client id (D-07). Routes = all 21 in `INTERFACES.md` §3 → the Lambda. CORS: origins = Amplify domain + `http://localhost:5173` only, headers `Authorization, Content-Type`, methods `GET, POST, PUT, OPTIONS` (D-37). Default stage throttling burst 50 / rate 25; `POST /groups/{id}/join` burst 10 / rate 5 (D-36) |
| IAM (Lambda role) | Least privilege (D-38): only `GetItem, PutItem, UpdateItem, DeleteItem, Query, BatchGetItem` (+ transaction use is covered by those item actions) on the three table ARNs and `…/index/GSI1`; CloudWatch Logs write. **No `dynamodb:*`, no `Scan`, no `*` resources** |
| Outputs | `ApiUrl`, `UserPoolId`, `UserPoolClientId`, table names, Lambda name, log group name |

Validate with `sam validate --lint` and `sam build`. Deploy dev first: `sam deploy --guided --profile warmwish --region ap-south-1 --stack-name warmwish-dev --parameter-overrides Stage=dev`. Prod later with `Stage=prod` (separate stack). Amplify domain for CORS is added once Amplify exists (parameter `AmplifyOrigin`).

## 5. Amplify Hosting
- Connect GitHub repo, branch `main`, monorepo app root `frontend`. `amplify.yml`:
  `applications: [{ appRoot: frontend, frontend: { phases: { preBuild: { commands: [npm ci] }, build: { commands: [npm run build] } }, artifacts: { baseDirectory: dist, files: ['**/*'] }, cache: { paths: [node_modules/**/*] } } }]`
- Environment variables in the Amplify console: `VITE_API_URL`, `VITE_COGNITO_USER_POOL_ID`, `VITE_COGNITO_CLIENT_ID`, `VITE_AWS_REGION`, `VITE_USE_MOCK=false` (none secret).
- **SPA rewrite:** `</^[^.]+$|\.(?!(css|gif|ico|jpg|js|png|txt|svg|woff|woff2|ttf|map|json|webp)$)([^.]+$)/>` → `/index.html` (200 rewrite) so `/join?token=…` survives refresh.
- Publish the live URL; add it to the API's CORS parameter and redeploy.

## 6. Publish hand-offs (M1) in `docs/notes/part-3-notes.md`
`VITE_API_URL`, pool id, client id, Amplify URL, table names, how to run the smoke test, and **3 pre-confirmed dev test users** (emails + a note that passwords are shared out-of-band, not in Git). Create users with `aws cognito-idp admin-create-user` + `admin-set-user-password --permanent`.

## 7. Scripts (`scripts/`)
- **`seed.py --stack dev|prod`** (D-57; refuse without the flag): create 6 confirmed users, one `OPEN` group with wishlists, wishes and one exclusion pair. Use the **public API** with real tokens (via Cognito admin auth) rather than writing tables directly, so data matches app logic. Print how to reset.
- **`smoke_test.py --stack …`**: sign in → create group → 2–4 joins → exclusions → draw → each user reveals → integrity report all true; exit non-zero on failure.
- Python scripts use `boto3` + `urllib`/`requests` from a local venv; not part of the Lambda package.

## 8. Security test suite (D-40) — `scripts/security/` (you own)
Run against the deployed **dev** stack with two real users (A organizer, B member) and a third outsider C:
- [x] No/garbled/expired JWT → 401 on every route, including a Cognito-signed token after its five-minute expiry.
- [x] Outsider C → **404** on the 19 group-scoped routes; the two global `/groups` routes only require authentication, and `/join` succeeds only with a valid invite (invalid invite → 404).
- [x] B cannot read A's wishlist/exclusions via any endpoint; `GET /members` leaks no private keys.
- [x] B tampers with `{id}`, injects `sub`/`userSub`/`giverSub` in query or body → never receives anyone else's assignment.
- [x] `GET /reveal` returns only the caller's recipient; A (organizer) gets their own, not B's.
- [x] No route returns a list of assignments (enumerate the route table).
- [x] Non-organizer calling draw/settings/invite/complete/rescue → 403.
- [x] Withdrawn user → **404** on group-scoped resources; rejoining returns the contract's `409 ALREADY_MEMBER`.
- [x] CORS: request from a foreign origin gets no `Access-Control-Allow-Origin`.
- [x] Throttle: burst on `/join` eventually returns 429.
- [x] Logs: after the run, scan the Lambda log group for tokens, invite codes, wishlist text, `sub`s paired with assignments (must find none).
Paste results into your notes (D-59).

## 9. Observability
CloudWatch alarms: Lambda `Errors > 0` and `Throttles > 0` (SNS email optional). Save a Logs Insights query for the demo, e.g. `fields @timestamp, routeKey, status, durationMs | sort @timestamp desc | limit 20`. Optional small dashboard only after core is done.

## 10. CI (D-56) — `.github/workflows/ci.yml`
On PR and push to `main`: backend `pip install -r requirements-dev.txt && pytest`; frontend `npm ci && npm run build && npm run lint`; secrets scan (gitleaks action); fail on `Scan(` in `backend/` (simple grep step) and on any `dangerouslySetInnerHTML` in `frontend/src`. Red CI blocks merge.

## 11. Delivery tasks (M4)
- **Production:** deploy `warmwish-prod`; point Amplify prod env vars at it; run seed (`--stack prod`) and smoke test; verify from a fresh browser/incognito.
- **`docs/api-documentation.md`:** concise human-readable version of `INTERFACES.md` (route table + examples).
- **README** (required sections): overview · problem · solution · features · architecture diagram (export mermaid from `architecture.md` as an image) · AWS services used · database design · installation · deployment · screenshots · security considerations · team contributions · AI tools used (**only tools actually used**, compiled from each part's notes, D-60) · links to demo video and live URL.
- **AWS proof screenshots:** Amplify app, Cognito users, API Gateway routes + authorizer, Lambda log stream in CloudWatch, DynamoDB items (show **no** real personal data), alarms.
- **Verify:** repo is public (open in a logged-out browser), deployed URL works, README renders, video link works and is < 3:00.
- **Demo script and recording plan** (`docs/demo-script.md`): follow the storyline in `CONTEXT.md` §7 with exact clicks, which accounts, which seed data, fallback clips.

## 12. Tasks (tick here; evidence in `docs/notes/part-3-notes.md`)
**M0** — [x] **P3-01** repo + docs + skeleton + labels · [x] **P3-02** billing alert, region, MFA, CLI profile · [x] **P3-03** CI
**M1** — [x] **P3-04** `template.yaml` · [x] **P3-05** dev stack · [x] **P3-06** Amplify Hosting + `amplify.yml` + SPA rewrite · [x] **P3-07** publish `VITE_*` + test users

Production deployment is P3-13 (M4), after the M3 exit; P3-05 for M1 is complete when the dev stack is deployed.
**M2** — [x] **P3-08** seed script · [x] **P3-09** smoke test (live five-user dev flow passed; evidence in `docs/notes/part-3-notes.md`)
**M3** — [x] **P3-10** security suite · [x] **P3-11** alarms + Logs Insights query · [ ] **P3-12** *(stretch)* split Lambda into `CoreFunction` (no Assignments access) and `AssignmentsFunction` (draw/reveal/withdraw/complete) from the same code (D-18)
**M4** — [x] **P3-13** production deploy · [x] **P3-14** api-documentation · [ ] **P3-15** README (demo recording URL still required by the README checklist) · [ ] **P3-16** AWS screenshots (console evidence still required) · [x] **P3-17** public repo/URL verification · [x] **P3-18** demo script and recording plan
**Ongoing** — [x] **P3-19** refresh `task.md`, merge PRs, apply contract changes

## 13. Acceptance criteria
- `sam deploy` works from a clean checkout; `sam validate --lint` passes.
- Dev smoke test passes; security suite passes and results are recorded.
- No secrets in Git (scan clean); IAM policy has no wildcard/`Scan`.
- Public URL loads, login works, full flow works on prod.

## 14. Pitfalls
- JWT authorizer **audience must be the app client id**, and the frontend must send the **ID token** (D-07) — the most common "401 forever" bug.
- CORS must list the exact Amplify origin (https, no trailing slash).
- Cognito default email sending has low daily limits; pre-create demo users with the seed script.
- Don't let teammates `sam deploy` to the same stack from different machines.
- `QUERY` on GSI needs `index/GSI1` in the IAM resource list.
- Transactions need the item-level permissions on **each** table involved.
