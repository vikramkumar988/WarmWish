# Part 2 — Backend core API (Python)

**Mission:** deliver the shared backend foundation (router, errors, database, authorization, logging) that Part 4 depends on, then every non-draw endpoint, with airtight authorization and validation.

## 0. Read first
`AGENTS.md` → `docs/CONTEXT.md` → `DECISIONS.md` → `architecture.md` → `INTERFACES.md` (§1–§5, §8–§12 are yours) → `AGENT_RULES.md` → this file.
Decisions that govern you: D-01, D-02, D-03, D-05, D-08, D-09, D-14, D-15, D-17, D-19, D-29 (OPEN withdraw bumps `inputVersion` — Part 4 implements it, but you define the helper pattern), D-32, D-33, D-34, D-35, D-38, D-39, D-45–D-52, D-62–D-65.

## 1. Ownership
- **You own all `backend/**` except Part 4's files.** Concretely: `app.py`; `handlers/{groups,members,me,wishlist,exclusions,wish,kindness}.py`; `services/{errors,responses,context,validation,constants,refs,authorization,database,logging}.py`; `requirements.txt`, `requirements-dev.txt`, `pytest.ini`; `tests/conftest.py`, `tests/api/**`.
- **Part 4 owns:** `handlers/{draw,reveal,withdraw,lifecycle}.py`, `services/{matching,draw_service,assignments_store}.py`, `tests/{matching,draw,e2e}/**`. Do not edit them. Your router refers to their handlers by **string** only (D-17).
- **You must not touch:** `frontend/**`, `infrastructure/**`, `.github/**`, README. Schema or IAM needs → Issue `needs-p3`.
- Only you edit `requirements*.txt`. Runtime deps: **none** beyond the standard library and `boto3` (D-39). Dev: `pytest`, `moto[dynamodb]`.

## 2. M0 deliverables — publish these FIRST (they unblock Part 4)

Implement exactly the signatures in `INTERFACES.md` §11–§12.

| File | Requirements |
|---|---|
| `services/errors.py` | `ApiError(status, code, message, details=None)` |
| `services/responses.py` | `ok(data, status=200)` → `{"statusCode", "headers": {"Content-Type":"application/json"}, "body": json}`; `error_response(ApiError, request_id)` building the envelope (§1) |
| `services/context.py` | `RequestContext` built from the payload-v2 event: `sub` from `requestContext.authorizer.jwt.claims.sub` (missing ⇒ 401-style `ApiError`), `route_key`, `request_id`, `pathParameters` (`id` → `group_id`), query, JSON body (invalid JSON or non-object ⇒ `VALIDATION_ERROR`; empty ⇒ `{}`) |
| `services/constants.py` | `MIN_PARTICIPANTS=3`, `MAX_PARTICIPANTS=40`, limits from D-51, status/member-status enums, `KINDNESS_CHALLENGE_IDS = {kc-01…kc-08}` |
| `services/validation.py` | `clean_text(value, min, max, field)` (NFC normalise, strip control chars, trim, bound), `require_int`, `require_list_of_text`, `reject_unknown_keys(body, allowed)`; raises `VALIDATION_ERROR` with `details` that never echo private values |
| `services/refs.py` | `member_ref(group_id, sub) = sha256(f"{group_id}:{sub}:ref").hexdigest()[:16]` |
| `services/database.py` | `table_names()` from env (D-09), `client()`, `get_group`, `get_member`, `list_members` (Query by PK, paginate), `now_iso()` (`YYYY-MM-DDTHH:MM:SSZ`), `new_id()`, (de)serialization helpers; **never `Scan`** (D-38) |
| `services/authorization.py` | `load_group_access(ctx, organizer_only, allowed_statuses, consistent)` — order per D-48: group missing → 404; member missing or `WITHDRAWN` → 404; organizer check → 403 `FORBIDDEN`; status check → 409 (`GROUP_NOT_OPEN` when exactly `{"OPEN"}`, else `INVALID_GROUP_STATE`). Returns `GroupAccess(group, member, is_organizer)` |
| `services/logging.py` | `log_event(request_id, route_key, status, duration_ms, error_code=None)` → one JSON line; **no other fields accepted** (D-35) |
| `app.py` | `lambda_handler`: build ctx → resolve `routeKey` in the route table of §12 via `importlib` (lazy) → call → catch `ApiError` → standard envelope; any other exception → 500 `INTERNAL_ERROR` with only `requestId`; always `log_event` once. OPTIONS handled by API Gateway CORS, not here |
| `tests/conftest.py` | moto fixture creating the three tables + GSI1 exactly per `INTERFACES.md` §10 (reads names from env); helper factories `make_group(...)`, `make_member(...)`, `make_event(route_key, sub, path_params, body)` that Part 4 will also use |

Part 4 can build against these immediately. Announce completion in `docs/notes/part-2-notes.md` with the import paths and one usage example.

## 3. Endpoint specs

All handlers: `def fn(ctx: RequestContext) -> dict` returning `ok(...)`. Call `load_group_access` first for group routes; validate the body **last** (D-48).

### M1
- **`create_group`** (`POST /groups`): validate `groupName` (3–60), budgets (ints, `0 ≤ min ≤ max ≤ 100000`), `displayName`. Generate `groupId = secrets.token_hex(8)`, `CODE` = 10 Crockford-base32 chars via `secrets`, `inviteCodeHash = sha256(f"{groupId}:{CODE}")`. One `TransactWriteItems`: Put Groups (`attribute_not_exists(groupId)`, `status=OPEN`, `drawVersion=0`, `inputVersion=0`, `rescueTasks=[]`, `integrityReport=NULL`) + Put Members for organizer (ACTIVE, `GSI1PK/GSI1SK` set). Return 201 `{group, inviteToken}`.
- **`list_groups`**: Query GSI1 (`USER#sub`), keep ACTIVE, `BatchGetItem` Groups, return `{groupId, groupName, status, isOrganizer}`.
- **`get_group`**: any status; response per INTERFACES §4 (`memberCount` = ACTIVE members; `openRescueTasks` only for organizer; never internal fields).
- **`get_me`** (`GET /groups/{id}/me`): own wishlist, exclusions **as memberRefs**, `winterWish` (without `pledgedBySub`), `memberRef`, `displayName`, `isOrganizer`.
- **`join_group`**: order is special (D-46). Parse `inviteCode` + `displayName` shape cheaply; load group; compute `sha256` of the supplied code against the stored hash — **if the group is missing compare against a dummy hash** so work is identical — then `hmac.compare_digest`. Any failure ⇒ 404 `INVALID_INVITE` (same message). After success: status must be `OPEN` (`GROUP_NOT_OPEN`); existing member row (ACTIVE *or* WITHDRAWN) ⇒ `ALREADY_MEMBER`; ACTIVE count ≥ 40 ⇒ `GROUP_FULL`. Write: `TransactWriteItems` = Put member (`attribute_not_exists(userSub)`) + Update group (`status = OPEN`, `inputVersion = inputVersion + 1`). Cancellation reasons map to the right error (re-read if needed).
- **`list_members`**: ACTIVE only; fields exactly per D-50/D-62 (`memberRef, displayName, isOrganizer, isMe, hasWishlist, hasExclusions`). Never `sub`, wishlist, exclusions, pledge info.

### M2
- **`put_wishlist`**: allowed unless `COMPLETED`; `items` list ≤ 20, each 1–80; replace whole list on caller's own row.
- **`put_exclusions`**: `OPEN` only; body `{excludedMemberRefs}` ≤ 10, unique, no self, each must map to an ACTIVE member (build ref→sub map from `list_members`); store **subs** in `exclusions`. Transaction: Update my member row + Update group (`status = OPEN`, `inputVersion + 1`) (D-02). Respond with refs.
- **`update_settings`** (organizer, `OPEN`): optional `groupName`, `budgetMin`, `budgetMax`; re-validate `min ≤ max` using merged values; reject empty body.
- **`rotate_invite`** (organizer, `OPEN`): new `CODE`, conditional Update of `inviteCodeHash` (`status = OPEN`); return token once.

### M3
- **`put_wish`**: body must be exactly `{text}` **or** `{memberRef, pledge}` (D-63), else `VALIDATION_ERROR`.
  - *Own wish:* not allowed in `COMPLETED` (`INVALID_GROUP_STATE`); if existing wish is `PLEDGED` ⇒ `WISH_ALREADY_PLEDGED`; set `{text, status:OPEN, createdAt}` or clear with `null` (condition on current status).
  - *Pledge:* target ≠ self (`CANNOT_PLEDGE_OWN_WISH`); target must be an ACTIVE member with a wish (else `NOT_FOUND`); conditional Update on target item: `winterWish.status = OPEN` → `PLEDGED`, `pledgedBySub = caller`; failure ⇒ `WISH_ALREADY_PLEDGED`.
  - *Unpledge:* condition `pledgedBySub = caller` → status `OPEN`, remove `pledgedBySub`; failure ⇒ `PLEDGE_NOT_YOURS`.
  - Response never includes `pledgedBySub`; `pledgedByMe` is computed.
- **`get_wishes`**: other ACTIVE members' wishes only (D-33).
- **`get_kindness` / `post_kindness`**: caller's `kindnessCompleted` only; `challengeId ∈ KINDNESS_CHALLENGE_IDS`; idempotent (`list_append` guarded by `NOT contains(...)`); allowed in every status (D-34).

## 4. Security checklist (you enforce)
- [ ] Identity only from claims; any `sub`/`userSub` field in a body is ignored (and unknown keys rejected).
- [ ] D-48 order in every group handler (via `load_group_access`).
- [ ] No response contains `sub`, email, `inviteCodeHash`, `pledgedBySub`, another member's wishlist/exclusions.
- [ ] All writes conditional / transactional per D-02, D-47.
- [ ] No `Scan` (grep in CI / tests).
- [ ] Logs through `log_event()` only; error messages contain no private data.
- [ ] Invite compare uses `hmac.compare_digest`; failure path timing equalised (D-46).

## 5. Tests (`backend/tests/api/**`, moto — D-16)
For every handler: happy path · 400 (bad body, unknown keys, limits) · non-member 404 · withdrawn 404 · organizer-only 403 · wrong status 409. Plus:
- `join`: wrong code, rotated code and unknown group return byte-identical error bodies (except `requestId`); duplicate join; full group (40); join after draw ⇒ `GROUP_NOT_OPEN`; concurrent join vs draw simulation (status changed ⇒ rejected).
- `exclusions`: unknown ref, self, duplicates, > 10; `inputVersion` increments.
- `members`: assert **no** forbidden keys anywhere in the response JSON (recursive key scan).
- `wish`: pledge race (second pledge fails), unpledge by non-pledger, own-wish pledge, response never leaks the pledger.
- `app.py`: unknown route 404, handler exception ⇒ 500 envelope with no stack trace.

## 6. Tasks (tick here; evidence in `docs/notes/part-2-notes.md`)
**M0** — [ ] **P2-01** router + context + responses + errors · [ ] **P2-02** database, refs, constants, validation, invite helpers · [ ] **P2-03** authorization · [ ] **P2-04** logging · [ ] **P2-05** conftest + factories
**M1** — [ ] **P2-06** create/list/get group + `me` · [ ] **P2-07** join · [ ] **P2-08** members
**M2** — [ ] **P2-09** wishlist + exclusions · [ ] **P2-10** settings + invite rotation
**M3** — [ ] **P2-11** wish + wishes + pledge · [ ] **P2-12** kindness
**M4** — [ ] **P2-13** full handler test matrix green · [ ] **P2-14** privacy review of logs and responses

## 7. Acceptance criteria
- `cd backend && pytest tests/api -q` green; output pasted.
- `sam local invoke` or the dev stack returns the exact JSON shapes of `INTERFACES.md` (compare with a sample for each route).
- Part 4 can import `load_group_access`, `list_members`, `client`, `table_names`, `make_event` with no changes.
- A non-member always receives 404; no endpoint reveals another member's private data.

## 8. Hand-offs
- **Out (M0):** helper modules on `main` + usage note → Part 4. **Out (M1+):** endpoint list live on dev → Parts 1, 3.
- **In:** table names/schema (INTERFACES §10) ↔ Part 3's template; if you need an extra attribute or index, Issue `contract-change` (D-61).

## 9. Pitfalls
- DynamoDB returns `Decimal`; convert to `int` before JSON.
- `TransactWriteItems` cancellation reasons are positional; map them carefully.
- Reserved words (`status`, `name`) need `ExpressionAttributeNames`.
- Don't return the raw item from DynamoDB — always build the response shape explicitly.
- Don't import Part 4 modules; use the lazy route table.
