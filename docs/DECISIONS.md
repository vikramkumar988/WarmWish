# WarmWish — Decision Log

Decisions marked **NEW** extend or clarify the original brief to remove ambiguity and prevent merge conflicts.
They are binding for all four parts. **The team should read this once and veto anything it dislikes *before* M0 is merged.**
After M0, changes go through the contract-change protocol in `AGENT_RULES.md`.

Sections: **A** Identity & invites · **B** Data & concurrency · **C** API & auth · **D** Matching, draw, reveal · **E** Withdrawal & lifecycle · **F** Winter Warmth & kindness · **G** Security & observability · **H** Frontend · **I** Delivery & process.

---

## A. Identity & invites

| ID | Decision | Why |
|---|---|---|
| D-01 | **Invite token = `<groupId>.<CODE>`.** `groupId` = 16 hex chars (`secrets.token_hex(8)`). `CODE` = 10 chars of Crockford base32 (no `I L O U`), ~50 bits. DB stores `inviteCodeHash = sha256(groupId + ":" + CODE)` hex. Compare with `hmac.compare_digest`. Token shown **once** at creation / rotation. | Brief requires hashed codes, but `POST /groups/{id}/join` needs the `groupId` in the path. Putting it in the token means no extra GSI or scan. |
| D-07 | JWT authorizer validates the Cognito **ID token** (`aud` = app client id). Frontend sends `Authorization: Bearer <idToken>`. | Cognito access tokens have no `aud`, so the HTTP API authorizer audience check would fail. |
| D-20 | Cognito: email as username, required attributes `email` and `name`, email verification code at sign-up. Demo accounts are created and confirmed by Part 3's seed script (admin API), not by hand. | Real sign-up flow works for judges; demo stays reliable. |
| D-45 | **NEW** Invite rotation (`POST /groups/{id}/invite`) is organizer-only and allowed only while the group is `OPEN`. Rotating replaces the stored hash, so the old token stops working immediately. Joining is allowed only while `OPEN` (`GROUP_NOT_OPEN` otherwise). | Late joiners after a draw would have no assignment and break the "everyone matched" guarantee. |
| D-46 | **NEW** Every failed join (unknown group, wrong code, rotated code) returns the **same** 404 `INVALID_INVITE` after doing the same amount of work (hash + constant-time compare against a dummy if the group is missing). | Stops callers from learning whether a `groupId` exists or whether only the code was wrong. |

## B. Data & concurrency

| ID | Decision | Why |
|---|---|---|
| D-02 | **NEW** Groups table gets `inputVersion` (Number, starts 0). Any write that changes the set of ACTIVE members or any member's exclusions while group is `OPEN` must be a `TransactWriteItems` that checks `status = OPEN` and increments `inputVersion`. Draw requires `inputVersion` to be unchanged since it read the inputs. | Prevents a draw from using stale members/exclusions (join/exclusion/withdraw racing a draw). |
| D-03 | **NEW** Additive attributes only; still exactly **3 tables**. Groups: `inputVersion`, `integrityReport`, `rescueTasks`. Members: `winterWish`, `kindnessCompleted`, `GSI1PK`, `GSI1SK`. | Wishes, kindness and rescue need storage; a 4th table is unnecessary at ≤40 members. |
| D-05 | `MIN_PARTICIPANTS = 3`, `MAX_PARTICIPANTS = 40`. The matching *module* still supports 2 people (unit-tested); the *API* requires 3. | A 2-person Secret Santa is a trivial swap; 40 keeps the draw inside one DynamoDB transaction (≤100 actions). |
| D-09 | Table names come from env vars. Prod uses the brief's names (`WarmWishGroups`, ...). Dev stack uses `WarmWishGroups-dev`, etc. | Lets the team test without touching demo data. Code must never hard-code names. |
| D-19 | All JSON fields are `camelCase` (matches DynamoDB attribute names). Python internals use `snake_case`; convert only at the boundary. | One naming convention across the contract. |
| D-47 | **NEW** DynamoDB uses **on-demand** billing, point-in-time recovery on in prod only, and no TTL. Timestamps are ISO-8601 UTC strings (`2026-12-18T10:15:00Z`). All writes that must not overwrite use `ConditionExpression` (`attribute_not_exists` or a state/version check). | No capacity planning for beginners; ISO strings sort and are readable in the console for the demo. |

## C. API & auth

| ID | Decision | Why |
|---|---|---|
| D-04 | **NEW** 9 extra endpoints beyond the original 12 (see `INTERFACES.md`): `GET /me`, `POST /invite` (rotate), `GET /integrity`, `POST /complete`, `GET /rescue-tasks`, `POST /rescue-tasks/{taskId}/resolve`, `PUT /wish`, `GET /wishes`, `GET /kindness`. | Needed by the required pages / features; each is small. |
| D-08 | Non-members hitting group endpoints get **404 `NOT_FOUND`** (not 403). Members who lack a role get 403. | Does not reveal that a group exists. |
| D-17 | **One Lambda** with internal routing by `event["routeKey"]` (API GW payload v2). Route table is string-based (`"handlers.draw:handle_draw"`, resolved lazily) so parts never import each other's code at module load. | Simple deploy; removes import-order coupling between parts. |
| D-18 | Stretch (Part 3, only if core is done): split into two functions from the same code — `CoreFunction` (no access to Assignments table) and `AssignmentsFunction` (draw/reveal/withdraw). | Real IAM isolation of the confidential table; a single function cannot be restricted per-handler. |
| D-48 | **NEW** Fixed authorization order inside every group handler (implemented once in `services/authorization.py`): (1) `sub` from JWT claims → (2) load group, missing ⇒ 404 → (3) load caller's member row, missing or `WITHDRAWN` where ACTIVE is required ⇒ 404 → (4) organizer check if needed ⇒ 403 → (5) group-status check ⇒ 409 → (6) body validation ⇒ 400. | A single, predictable order stops handlers leaking information through differing error codes. |
| D-49 | **NEW** Error envelope is the same on every route and is defined in `INTERFACES.md`. Messages are human-readable and never contain wishlists, exclusions, codes, tokens or other members' data. Unhandled exceptions return 500 `INTERNAL_ERROR` with only a request id. | Predictable frontend handling; no data leakage via error text. |
| D-50 | **NEW** `PUT /groups/{id}/settings` is organizer-only and allowed only while `OPEN`; it may change `groupName`, `budgetMin`, `budgetMax`. `GET /members` returns, per ACTIVE member: `displayName`, `isOrganizer`, `isMe`, `hasWishlist`, `hasExclusions`. It never returns another member's wishlist, exclusions, wish pledge state or `sub`. | Dashboard needs progress info; privacy forbids more. |
| D-51 | **NEW** Input limits (backend validates, frontend mirrors): `groupName` 3–60 chars; `displayName` 1–40; budgets are whole numbers in **INR (₹)**, `0 ≤ budgetMin ≤ budgetMax ≤ 100000`; wishlist ≤ 20 items, each 1–80 chars; exclusions ≤ 10 entries, each an ACTIVE member `sub` other than self, no duplicates; wish text 1–140 chars. Control characters are stripped; text is stored as plain text. | Bounded payloads, bounded DynamoDB item size, and a currency that matches the audience. |
| D-52 | **NEW** Exclusions are **directed**: "A excludes B" means A is never matched to give to B; it does not stop B giving to A. The UI may offer "also exclude in reverse" as a convenience, but it is just a second ordinary exclusion. | Matches the brief ("directed exclusions" test) and keeps the algorithm input simple. |

## D. Matching, draw, reveal

| ID | Decision | Why |
|---|---|---|
| D-13 | Reveal **freezes before it discloses**: the group is conditionally moved to `REVEALING` *before* the recipient is returned. | A concurrent redraw can never change an assignment someone has already seen. |
| D-21 | **NEW** `services/matching.py` is **pure Python**: no boto3, no I/O, no global state. It builds candidate lists (everyone except self and excluded), shuffles givers and each candidate list with `secrets.SystemRandom`, and runs **Kuhn's augmenting-path algorithm** to find a maximum bipartite matching. If the matching is smaller than the number of participants it raises a typed `NoValidMatching` error. Exact signatures are in `INTERFACES.md`. | Testable without AWS; randomness is cryptographically sourced; augmenting paths find a perfect matching whenever one exists, unlike naive shuffle-and-retry. |
| D-22 | **NEW** A separate function `validate_matching()` re-checks the result **independently** (never reusing the matcher's internal structures): same key set as participants, values form a permutation, no self-pairs, no excluded pairs. Draw calls it before writing and stores the outcome in the integrity report. A failed validation aborts the draw (500, nothing saved). | Brief: "Never assume random shuffling alone produces a valid result." |
| D-23 | **NEW** Draw is **one** `TransactWriteItems`: a `Put` per assignment row (`groupId`, `giverSub`, `recipientSub`, `drawVersion`, `createdAt`) + one `Update` on the group (`status OPEN→DRAWN`, `drawVersion + 1`, `integrityReport`, condition `status = OPEN AND inputVersion = :expected`). Max actions = 40 + 1. A cancelled transaction maps to 409 `DRAW_CONFLICT`; the caller may retry. | All-or-nothing; no partial draw can ever exist. |
| D-24 | **NEW** Draw is allowed **only** for the organizer, only while `OPEN`, with ≥ 3 ACTIVE members. Impossible configurations return 422 `NO_VALID_MATCHING` with a generic message (it may say "exclusions make a draw impossible" but never names who). | Privacy: the error must not reveal individual exclusions. |
| D-25 | **NEW** The **Draw Integrity report** is stored on the group as `integrityReport` and returned by `GET /integrity` to any ACTIVE member. Shape: `{drawVersion, generatedAt, participantCount, checks: {noSelfAssignments, exclusionsRespected, everyGiverHasOneRecipient, everyRecipientAppearsOnce, noPartialAssignments, savedAtomically}}` — booleans only, never any giver→recipient pair. `savedAtomically` is set to true only in the same transaction that writes the assignments. | Satisfies the dashboard requirement without any path to the mapping. |
| D-26 | **NEW** `GET /groups/{id}/reveal` is **idempotent**. First call: conditional update `DRAWN→REVEALING` (sets `revealStartedAt`); later calls skip it. Response: recipient `displayName`, recipient `wishlist`, recipient's `winterWish` text, `recipientWithdrawn` flag, `drawVersion`. It never returns exclusions, `sub`s or any other assignment. A caller always reads only the row keyed by **their own** `sub`. | Idempotent reveals are safe on refresh; strict scoping to the caller's `sub` kills URL/parameter tampering. |
| D-27 | **NEW** Reveal in status `OPEN` ⇒ 409 `NOT_DRAWN`. Reveal by a member with no assignment (joined later is impossible; withdrawn) ⇒ 404. | Clean, testable edge cases. |
| D-53 | **NEW** Because `GET /reveal` has a side effect (it freezes the draw), the UI must call it **only after an explicit tap on the gift box**, never automatically on page load or prefetch. | Prevents accidentally freezing a draw just by opening the page. |

## E. Withdrawal & lifecycle

| ID | Decision | Why |
|---|---|---|
| D-06 | The organizer is a normal member (auto-added on create) and **cannot withdraw** in the MVP (`ORGANIZER_CANNOT_WITHDRAW`). | Avoids orphaned groups and organizer hand-over complexity. |
| D-10 | Work is split by **file ownership**, not by feature, and draw/reveal/withdraw endpoints belong to Part 4. README, screenshots, seed data belong to Part 3. | Zero shared files → no merge conflicts; load balanced. |
| D-11 | Post-reveal withdrawal creates **rescue tasks** of type `ORPHANED_RECIPIENT` for each ACTIVE recipient who just lost their giver. The affected giver (whose recipient left) sees a notice on the reveal page. The organizer learns only about the orphaned recipients, never the full mapping. | Concrete interpretation of "organizer-managed rescue gift". |
| D-12 | Pre-reveal withdrawal: attempt a redraw in one transaction. If **no valid redraw exists**, still withdraw the member, delete all assignments, set group back to `OPEN`, bump `drawVersion`; organizer must fix exclusions and draw again. | Never blocks a person from leaving; never leaves a half-valid draw. |
| D-28 | **NEW** Group state machine (full detail in `architecture.md`): `OPEN → DRAWN → REVEALING → COMPLETED`, plus `DRAWN → OPEN` only through the D-12 fallback. No other transition exists. Every transition is a conditional write on the current status. | Makes illegal transitions impossible by construction and easy to test. |
| D-29 | **NEW** Withdrawal while `OPEN` (before any draw) just marks the member `WITHDRAWN` and bumps `inputVersion` in a transaction. Any other member's exclusion pointing at the withdrawn person is ignored by the draw. | Simple; no cascade edits to other people's data. |
| D-30 | **NEW** After the first reveal a withdrawn member's assignment rows are **left untouched**. Rescue tasks are stored in `rescueTasks` on the group as `{taskId, type, recipientDisplayName, status: OPEN\|RESOLVED, createdAt, resolvedAt?}`. `POST /rescue-tasks/{taskId}/resolve` is organizer-only and idempotent. The organizer arranges the rescue gift offline; the app only records that it was handled. Tasks hold the orphaned recipient's **name only**, never their former giver. | Freeze guarantee + organizer visibility without exposing the mapping. |
| D-31 | **NEW** `POST /groups/{id}/complete` is organizer-only, allowed from `REVEALING` only, and moves the group to `COMPLETED`. Afterwards everything is read-only except `GET` calls and kindness. | A defined end state so the demo can show a full lifecycle. |
| D-32 | **NEW** A withdrawn member can no longer reach any group endpoint (404 like a non-member) and cannot rejoin the same group. | Keeps the member set monotonic after the draw; avoids a rejoin racing a rescue task. |

## F. Winter Warmth & kindness

| ID | Decision | Why |
|---|---|---|
| D-14 | Wish pledge model: `winterWish = {text, status: OPEN\|PLEDGED, createdAt, pledgedBySub?}`. `pledgedBySub` is stored for dedupe/"pledgedByMe" and **never returned** to anyone else. One pledge per wish. | Keeps Winter Warmth lightweight yet anonymous. |
| D-15 | Kindness challenge catalog is fixed: ids `kc-01 … kc-08` (see `INTERFACES.md` §9). Backend validates ids; frontend renders titles from its own constant that mirrors the table. | No extra table / endpoint for the catalog content. |
| D-33 | **NEW** `GET /wishes` returns, for each OTHER ACTIVE member who has a wish: `memberRef` (opaque, stable per group), `displayName`, `text`, `status`, and `pledgedByMe`. Pledge/unpledge actions are part of the `PUT /wish` / wishes flow defined in `INTERFACES.md`. Members cannot pledge their own wish; the wisher sees `status: PLEDGED` but never who pledged. Wishes exist in every group status except that new wishes are not accepted after `COMPLETED`. | Pledging needs to know whom to help, but the pledger's identity must stay anonymous. |
| D-34 | **NEW** `POST /groups/{id}/kindness` takes `{challengeId}` and marks it completed for the caller. It is idempotent and private: `GET /kindness` returns only the caller's own completed ids. No leaderboard. | Lightweight and avoids social pressure. |

## G. Security & observability

| ID | Decision | Why |
|---|---|---|
| D-35 | **NEW** Logging is structured JSON with only: `requestId`, `routeKey`, `status`, `durationMs`, `errorCode`. **Never** log bodies, headers, wishlists, exclusions, invite tokens, JWTs, `sub`s next to assignments, or assignment data. CloudWatch log group retention = 14 days. A shared `log_event()` helper (Part 2) is the only logging path. | Brief forbids sensitive data in CloudWatch; one helper makes it enforceable and greppable. |
| D-36 | **NEW** API throttling at the HTTP API stage: default burst 50 / rate 25 rps. Tighter route-level limit on `POST /groups/{id}/join` (burst 10 / rate 5 rps) to slow invite guessing. | Brief requires throttling; the join route is the only brute-forceable one. |
| D-37 | **NEW** CORS allows only the Amplify domain and `http://localhost:5173`; headers `Authorization, Content-Type`; methods `GET, POST, PUT, OPTIONS`. No wildcard origin. | Least privilege for browsers. |
| D-38 | **NEW** IAM: the Lambda role gets only the specific DynamoDB actions it needs on the three tables (and the GSI), plus CloudWatch Logs. No `dynamodb:*`, no `Scan` permission, no wildcard resources. Therefore **no code path may use `Scan`**; all reads are key or GSI queries. | Least privilege is a stated requirement; forbidding `Scan` also keeps cost and latency flat. |
| D-39 | **NEW** The backend uses only the standard library and `boto3` (provided by the Lambda runtime). No third-party runtime dependencies. Test-only dependencies (`pytest`, `moto`) go in `requirements-dev.txt`. | Tiny package, no dependency-supply-chain risk, no layer needed. |
| D-40 | **NEW** The security test suite (Part 3) must prove, against a deployed dev stack with two real users: non-member → 404 on every group route; member A cannot see member B's wishlist/exclusions; changing `{id}`, `sub` or query/body fields never returns another user's assignment; no route returns a list of assignments; missing or malformed JWT → 401. Results are pasted into `docs/notes/part-3-notes.md`. | Brief: "Test that a participant cannot access another participant's assignment by changing a URL or request parameter." |

## H. Frontend

| ID | Decision | Why |
|---|---|---|
| D-41 | **NEW** All HTTP goes through one module, `frontend/src/services/api.js`, which attaches the ID token, parses the error envelope and throws typed errors. Components never call `fetch` directly. Group data lives in component/hooks state and is never written to `localStorage`. | One place to audit for token handling and leaks. |
| D-42 | **NEW** Routes: `/` landing · `/auth` register/login · `/groups/new` · `/join` (accepts `?token=` from invite links) · `/groups/:id` dashboard · `/groups/:id/wishlist` · `/groups/:id/exclusions` · `/groups/:id/reveal` · `/groups/:id/warmth` · `/groups/:id/kindness`. All except `/` and `/auth` are behind an auth guard. Invite links look like `<app-origin>/join?token=<groupId>.<CODE>`. | Matches the ten required pages. |
| D-43 | **NEW** Animations respect `prefers-reduced-motion`. Snowfall and confetti are purely decorative, never delay data display, and are disabled on very low-end settings. | "Do not sacrifice correctness or privacy for animations." |
| D-44 | **NEW** Theme tokens live in `tailwind.config.js`: burgundy `#5B1A2B`, cream `#FBF4E6`, muted gold `#C9A24B`, Christmas red `#B3262E`. Cards use `rounded-2xl` and soft shadows. Lucide icons only. No green-and-red blocks. | One shared palette, set by Part 1. |

## I. Delivery & process

| ID | Decision | Why |
|---|---|---|
| D-16 | Unit tests use **moto** (mock DynamoDB incl. transactions). Real AWS is used for integration / E2E / security tests. | Fast local tests, no cost, no shared-state collisions. |
| D-54 | **NEW** Milestones are **ordered gates, not calendar days**: **M0** repo skeleton, docs and contracts merged · **M1** auth + create/join group + deployed skeleton · **M2** wishlist, exclusions, matching, draw, reveal working end to end · **M3** withdrawal, integrity report, Winter Warmth, kindness · **M4** security tests passed, production deploy, README, screenshots, demo. A later milestone may start once its dependencies are merged, not when an earlier one is "perfect". If time runs short, protect priorities 1–7 from `CONTEXT.md`. | The team asked to ignore day-by-day timing; gates keep order without a schedule. |
| D-55 | **NEW** Git workflow: one branch per task named `part-<n>/<short-name>`; small PRs into `main`; commit prefix `[P<n>]`; rebase on `main` before opening a PR; at least one other part reviews any PR that touches a contract-adjacent file. Only Part 3 merges to `main` after CI is green during M0–M1; afterwards, anyone may merge their own approved PR. | Keeps `main` deployable and conflicts rare. |
| D-56 | **NEW** CI (Part 3): on every PR run `pytest` for the backend, `npm run build` and lint for the frontend, and a secrets scan. A red CI blocks merging. | Cheap safety net for beginners. |
| D-57 | **NEW** Demo data (Part 3 seed script): 6 demo users (all confirmed), one group in `OPEN` status with wishlists, wishes and one exclusion pair, so the live demo can show the draw, integrity report and reveal. The seed script requires an explicit `--stack dev\|prod` argument and refuses to run without it. | A reliable, repeatable demo without accidental writes to the wrong stack. |
| D-58 | **NEW** Lambda settings: Python 3.12, 256 MB, 10 s timeout, `ap-south-1`. Billing alert set before any resource is created. | Draw for 40 people is milliseconds; a low timeout bounds cost and runaway bugs. |
| D-59 | **NEW** "Done" requires evidence. Each part records, in its notes file, the test output / curl output / screenshot that proves each ticked task. A task without evidence is not done. | Repeats the non-negotiable in `AGENTS.md`; makes reviews quick. |
| D-60 | **NEW** AI tool disclosure: every part lists, in its notes file, the AI coding tools its human actually used. Part 3 compiles the final list in the README. Only tools that were really used are named. | Hackathon requires accurate disclosure. |
| D-61 | **NEW** Frozen-contract changes: if a part needs a change in `INTERFACES.md`, it opens an Issue labelled `contract-change`, explains why, lists affected parts, and waits for acknowledgement from each affected part before editing. Additive, backward-compatible fields still need the Issue. | Prevents silent contract drift between four parallel streams. |

## J. Amendments (added after reviewing parallel-work conflicts)

These resolve contradictions between earlier decisions and close ownership gaps. They take precedence over the rows they amend.

| ID | Decision | Why |
|---|---|---|
| D-62 | **NEW — amends D-50, D-51.** Members are identified in the API **only** by `memberRef`: `sha256(groupId + ":" + sub + ":ref")` hex, first 16 chars. Stable per group, opaque, computed by `services/refs.py` (Part 2). The API **never** returns a `sub`. `GET /members`, `GET /me`, `GET /wishes` return `memberRef`. `PUT /exclusions` takes `excludedMemberRefs` (≤ 10, each an ACTIVE member other than self, no duplicates); the server maps refs back to `sub`s. | D-50 forbids returning `sub`, yet D-51 required exclusions to be `sub`s — the exclusion UI could not have worked. |
| D-63 | **NEW — amends D-33, D-04.** `GET /me` is **group-scoped**: `GET /groups/{id}/me`. Pledging has no new route: `PUT /groups/{id}/wish` accepts exactly one of two body shapes — `{text}` (set or clear my own wish; `text: null` clears) **or** `{memberRef, pledge: true\|false}` (pledge or unpledge another member's wish). Any other shape → 400. | D-33 left pledge actions undefined. Reuses the approved route list. |
| D-64 | **NEW — amends ownership.** Part 2 owns **every** `backend/**` file not explicitly listed for Part 4, including `services/{errors,responses,context,validation,constants,refs}.py`, `requirements*.txt`, `tests/conftest.py`, `pytest.ini`. Part 4 additionally owns `services/draw_service.py`, `services/assignments_store.py`, `handlers/integrity` (inside `draw.py`), `tests/matching/**`, `tests/draw/**`, `tests/e2e/**`. Part 3 owns `task.md`, `roadmap.md`, `AGENTS.md`, `.gitignore`, `amplify.yml`, `scripts/**`. Part 1 is the only one who runs `npm install` / edits `package*.json`. | Removes every shared file; those were the only realistic merge-conflict spots. |
| D-65 | **NEW** Backend module contracts (error classes, `RequestContext`, `load_group_access`, database helpers, handler signature, route table names) are defined in `INTERFACES.md` §11–12. Part 2 publishes them as working code in M0; Part 4 codes against them. | Lets Part 4 write handlers in parallel without waiting for Part 2's full feature set. |
| D-66 | **NEW** Frontend must treat **any** 401 as "session expired → sign in again". The 401 from API Gateway's authorizer has a different body (`{"message":"Unauthorized"}`) from the app's error envelope. | The authorizer rejects before Lambda runs, so our envelope is not used. |
