# WarmWish — Architecture

Companion to `INTERFACES.md` (contracts) and `DECISIONS.md` (why). Region: `ap-south-1`.

## 1. System overview

```mermaid
flowchart LR
    U["User browser"] --> A["AWS Amplify Hosting<br/>React + Vite SPA"]
    U -- "sign up / sign in" --> C["Amazon Cognito<br/>User Pool"]
    C -- "ID token (JWT)" --> U
    U -- "HTTPS + Bearer ID token" --> G["API Gateway HTTP API<br/>JWT authorizer, throttling, CORS"]
    G -- "valid token only" --> L["AWS Lambda (Python 3.12)<br/>routing, authz, business logic"]
    L --> D1[("DynamoDB<br/>WarmWishGroups")]
    L --> D2[("DynamoDB<br/>WarmWishMembers + GSI1")]
    L --> D3[("DynamoDB<br/>WarmWishAssignments<br/>confidential")]
    L -- "structured logs" --> W["CloudWatch Logs + Alarms"]
```

Rules that never change: React never calls DynamoDB; no AWS secrets in the frontend or Git; JWT proves *who* you are, Lambda decides *what* you may do.

## 2. Request lifecycle and security layers

1. **API Gateway JWT authorizer** — rejects missing/invalid/expired ID tokens (401) before Lambda runs. Throttling applies here (D-36).
2. **Identity** — Lambda takes `sub` from the verified claims only.
3. **Authorization (D-48)** — group exists → caller is ACTIVE member → organizer if needed → status allowed → body valid. Implemented once in `services/authorization.py: load_group_access`.
4. **Business logic** — conditional writes / transactions (D-02, D-23, D-47).
5. **Response** — standard envelope; no private fields; structured log of 5 safe fields only (D-35).

## 3. Repository layout and owners

```
warmwish-aws-winter-hacks/
├── AGENTS.md  README.md  task.md  roadmap.md  WORK_SPLIT.md  .gitignore  amplify.yml   [P3]
├── .github/workflows/                                   [P3]
├── infrastructure/   template.yaml  samconfig.toml      [P3]
├── scripts/          seed.py  smoke_test.py             [P3]
├── screenshots/                                         [P3 collects, P1 supplies UI shots]
├── docs/
│   ├── CONTEXT.md DECISIONS.md architecture.md INTERFACES.md AGENT_RULES.md agent-kickoff-prompts.md  [frozen after M0]
│   ├── api-documentation.md                             [P3]
│   ├── parts/part-{1..4}-*.md                           [frozen briefs]
│   └── notes/part-{1..4}-notes.md                       [each part owns its own]
├── frontend/                                            [P1 — everything, incl. package*.json]
│   └── src/ components/ pages/ services/(api.js auth.js mockApi.js) hooks/ constants/ App.jsx main.jsx
└── backend/
    ├── app.py  requirements.txt  requirements-dev.txt  pytest.ini          [P2]
    ├── handlers/
    │   ├── groups.py members.py me.py wishlist.py exclusions.py wish.py kindness.py   [P2]
    │   └── draw.py reveal.py withdraw.py lifecycle.py                                 [P4]
    ├── services/
    │   ├── errors.py responses.py context.py validation.py constants.py refs.py
    │   ├── authorization.py database.py logging.py                                    [P2]
    │   └── matching.py draw_service.py assignments_store.py                           [P4]
    └── tests/
        ├── conftest.py  api/**                                                        [P2]
        └── matching/** draw/** e2e/**                                                 [P4]
```

## 4. Data model (full schema in `INTERFACES.md` §10)

Three tables, on-demand. Only access patterns are key/GSI queries (no `Scan`, D-38).

| Access pattern | How |
|---|---|
| Get group | `GetItem` Groups by `groupId` |
| My groups | Query `GSI1` where `GSI1PK = USER#<sub>`, then `BatchGetItem` Groups |
| Members of group | Query Members by `groupId` (≤ 40 items) — use `ConsistentRead` for draw/withdraw |
| My member row | `GetItem` Members `(groupId, sub)` |
| My assignment | `GetItem` Assignments `(groupId, callerSub)` — **only** the caller's own key |
| Delete all assignments (D-12) | Query Assignments by `groupId`, delete inside the transaction |

Concurrency fields: `status` (state machine), `drawVersion` (bumps whenever a full draw is saved or invalidated), `inputVersion` (bumps whenever ACTIVE members or exclusions change while `OPEN`).

## 5. Group state machine (D-28)

```mermaid
stateDiagram-v2
    [*] --> OPEN: create group
    OPEN --> DRAWN: draw (organizer, ≥3 members, valid matching)
    DRAWN --> DRAWN: withdraw + valid redraw (drawVersion+1)
    DRAWN --> OPEN: withdraw + no valid redraw (D-12)
    DRAWN --> REVEALING: first reveal (freeze)
    REVEALING --> REVEALING: withdraw -> rescue tasks
    REVEALING --> COMPLETED: organizer completes
    COMPLETED --> [*]
```

| Transition | Caller | Condition on Groups item |
|---|---|---|
| `OPEN → DRAWN` | organizer | `status = OPEN AND inputVersion = :read` |
| `DRAWN → DRAWN` (redraw) | withdrawing member | `status = DRAWN AND drawVersion = :read` |
| `DRAWN → OPEN` (fallback) | withdrawing member | `status = DRAWN AND drawVersion = :read` |
| `DRAWN → REVEALING` | any assigned member (first reveal) | `status IN (DRAWN, REVEALING) AND drawVersion = :assignmentVersion` |
| `REVEALING → COMPLETED` | organizer | `status = REVEALING` |

Member states: `ACTIVE → WITHDRAWN` (one way, D-32).

## 6. Matching and draw (Part 4)

```mermaid
flowchart TD
    A["POST /draw"] --> B["load_group_access: organizer + status OPEN"]
    B --> C["Read group + consistent Query members<br/>note inputVersion"]
    C --> D{"ACTIVE members >= 3?"}
    D -- no --> E["422 NOT_ENOUGH_PARTICIPANTS"]
    D -- yes --> F["compute_matching (Kuhn, SystemRandom)"]
    F -- NoValidMatching --> G["422 NO_VALID_MATCHING (generic)"]
    F -- matching --> H["validate_matching - independent re-check"]
    H -- fail --> I["500 INTERNAL_ERROR, nothing saved"]
    H -- pass --> J["ONE TransactWriteItems:<br/>Put assignment x n + Update group"]
    J -- cancelled --> K["409 DRAW_CONFLICT"]
    J -- committed --> L["200 + integrityReport"]
```
Transaction size: ≤ 40 Puts + 1 Update ≤ 41 actions (limit 100). Group Update: `SET status=DRAWN, drawVersion=drawVersion+1, integrityReport=:r` with condition `status = OPEN AND inputVersion = :iv`.

## 7. Reveal ordering (D-13, D-26, D-53)

1. `load_group_access` (ACTIVE member; status in DRAWN/REVEALING/COMPLETED).
2. Read **own** assignment `(groupId, ctx.sub)`; none ⇒ 404.
3. If status is `DRAWN`: conditional Update → `REVEALING`, `revealStartedAt = if_not_exists(...)`, condition `drawVersion = assignment.drawVersion`. On condition failure, re-read once (a redraw may have raced) and retry.
4. Only now read the recipient's member item and respond.
The frontend triggers this only from an explicit tap on the gift box.

## 8. Withdrawal flows (Part 4)

| Status | Action (all single transactions) |
|---|---|
| `OPEN` | Update member → `WITHDRAWN` (cond `ACTIVE`); Update group (cond `status=OPEN`, `inputVersion+1`) |
| `DRAWN` valid redraw | Update member; Put new assignments for remaining members; Delete withdrawn giver's old row; Update group (cond `status=DRAWN AND drawVersion=:v`) → `drawVersion+1`, new `integrityReport` |
| `DRAWN` no valid redraw | Update member; Delete every old assignment; Update group → `status=OPEN`, `drawVersion+1`, `integrityReport=NULL`, `inputVersion+1` |
| `REVEALING` | Update member; Update group (cond `status IN (REVEALING)`) appending rescue tasks. **No assignment row is touched.** One task per ACTIVE recipient whose giver is the withdrawn member |

Any condition failure ⇒ re-read and retry up to 3 times (the status may have moved, e.g. a reveal froze the draw), else `DRAW_CONFLICT`.
The giver whose recipient left learns of it on their reveal page (`recipientWithdrawn: true`). The organizer sees only orphaned recipients' **names** (D-30).

## 9. Who can see what

| Data | Self | Other member | Organizer | Anyone via API |
|---|---|---|---|---|
| Own wishlist / exclusions | ✔ | ✘ | ✘ | ✘ |
| Someone's wishlist | – | only their **giver**, via reveal | only an orphaned recipient's name in rescue tasks | ✘ |
| Assignment (who gives to whom) | own row only | ✘ | ✘ | **no list endpoint exists** |
| Integrity report | ✔ | ✔ | ✔ | booleans only |
| Wish pledger identity | own pledge | ✘ | ✘ | ✘ |
| `sub`, email, invite hash | ✘ | ✘ | ✘ | ✘ |

Known limitation (D-18): with one Lambda, IAM cannot stop non-assignment handlers from reading the Assignments table; this is enforced in code (`assignments_store.py` is the only importer) and by tests. D-18 stretch gives true IAM isolation.

## 10. Frontend structure (Part 1)

Routes per D-42, all but `/` and `/auth` behind an auth guard. One HTTP module `services/api.js` (D-41) attaches the ID token, unwraps `{data}`, converts `{error}` into typed errors, and sends users to `/auth` on any 401 (D-66). `services/mockApi.js` implements the same function names and `INTERFACES.md` shapes so UI work is not blocked. State lives in hooks/components, never `localStorage` (D-41). Auth uses `aws-amplify/auth` only.

## 11. Infrastructure (Part 3)

One SAM template, parameter `Stage` (`dev|prod`): Cognito User Pool + SPA client (no secret; SRP + refresh), 3 DynamoDB tables + GSI1, one Python 3.12 Lambda (256 MB, 10 s, D-58) with a 14-day log group, HTTP API with Cognito JWT authorizer (audience = client id) and CORS limited to Amplify + `http://localhost:5173` (D-37), stage throttling 50 burst / 25 rps and join route 10 / 5 (D-36), IAM policy limited to the exact DynamoDB actions on the three tables + GSI and no `Scan` (D-38). Amplify Hosting builds `frontend/` from `main` using `amplify.yml`, with an SPA rewrite to `/index.html`.

## 12. Testing strategy

| Layer | Owner | Tooling |
|---|---|---|
| Matching unit tests | P4 | pytest: 2-person valid, normal 5, large (40), everyone excludes one person, everyone excludes everyone, directed exclusions, duplicate ids, empty exclusions, no perfect matching, plus 200-run randomized property test |
| Handler tests (happy, 400, 403, 404, 409) | P2 / P4 | pytest + moto (D-16) |
| Race tests (join/exclusion/withdraw during draw, double reveal, reveal vs redraw) | P4 | pytest + moto with injected conflicting writes |
| E2E scenarios on dev stack | P4 | `backend/tests/e2e/` |
| Security suite (D-40) | P3 | two real Cognito users against dev stack |
| CI | P3 | pytest, `npm run build`, lint, secrets scan (D-56) |

## 13. Out of scope

Everything in the skip-list in `CONTEXT.md`. S3 / SNS / EventBridge only after the core is verified.
