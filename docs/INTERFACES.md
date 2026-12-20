# WarmWish — Interfaces (FROZEN CONTRACT)

> **Status: frozen at M0.** Do not rename or remove anything here. Changes follow D-61: open an Issue labelled `contract-change`, list affected parts, wait for their acknowledgement.
> Decisions referenced as `D-xx` live in `DECISIONS.md`. If this file and a decision disagree, the later decision number wins; report it.

Contents: 1 Conventions · 2 Errors · 3 Routes · 4 Group · 5 Members/exclusions/wishlist · 6 Draw/integrity/reveal · 7 Withdraw/rescue/complete · 8 Wishes · 9 Kindness · 10 DynamoDB schema · 11 Backend module contracts · 12 Route table · 13 Frontend env · 14 Status rules

---

## 1. Conventions

- **Base URL:** `VITE_API_URL` (HTTP API stage URL, no trailing slash). All routes below are relative to it.
- **Auth:** header `Authorization: Bearer <Cognito ID token>` on every route (D-07). Identity = `requestContext.authorizer.jwt.claims.sub`. **Never** read identity from path, query or body.
- **JSON:** `camelCase` everywhere (D-19). Timestamps ISO-8601 UTC, e.g. `2026-12-18T10:15:00Z` (D-47). Money is whole **INR** numbers (D-51).
- **Success envelope:** `{ "data": <payload> }` with HTTP 200 (201 for `POST /groups`).
- **Error envelope (every route, D-49):**
  ```json
  { "error": { "code": "NOT_FOUND", "message": "Human readable, no private data", "requestId": "abc-123" } }
  ```
- **Identity of other people:** only `memberRef` (D-62). The API never returns a `sub`, Cognito email, invite hash, or `pledgedBySub`. An organizer may explicitly share a separate contact method with active group members.
- **Validation limits (D-51):** `groupName` 3–60 · `displayName` 1–40 · `0 ≤ budgetMin ≤ budgetMax ≤ 100000` (integers) · wishlist ≤ 20 items, each 1–80 chars · exclusions ≤ 10 · wish text 1–140. Control characters stripped; plain text only. `MIN_PARTICIPANTS = 3`, `MAX_PARTICIPANTS = 40` (D-05).
- **Authorization order inside every group route (D-48):** 1 `sub` → 2 group exists (else 404) → 3 caller is ACTIVE member (else 404; withdrawn ⇒ 404, D-32) → 4 organizer if required (else 403) → 5 status rule (else 409) → 6 body validation (else 400).

## 2. Error codes

| code | HTTP | When |
|---|---|---|
| `VALIDATION_ERROR` | 400 | Body/path invalid (step 6). May include `details: {field: "reason"}` (never echo private values). |
| `CANNOT_PLEDGE_OWN_WISH` | 400 | Pledge target is the caller |
| *(authorizer)* | 401 | Missing/invalid/expired JWT. **Body is `{"message":"Unauthorized"}`, not our envelope** (D-66). |
| `FORBIDDEN` | 403 | Caller is a member but not the organizer |
| `NOT_FOUND` | 404 | Unknown group, non-member, withdrawn member, unknown task/wish target |
| `INVALID_INVITE` | 404 | Any failed join: unknown group, wrong or rotated code (identical response and work, D-46) |
| `GROUP_NOT_OPEN` | 409 | Action needs status `OPEN` |
| `NOT_DRAWN` | 409 | Reveal while `OPEN` (D-27) |
| `INVALID_GROUP_STATE` | 409 | Any other status mismatch (complete when not `REVEALING`, write in `COMPLETED`, …) |
| `ALREADY_MEMBER` | 409 | Join when already ACTIVE **or** previously withdrawn (D-32) |
| `GROUP_FULL` | 409 | 40 ACTIVE members |
| `DRAW_CONFLICT` | 409 | Transaction cancelled (inputs/state changed). Caller may retry (D-23) |
| `ORGANIZER_CANNOT_WITHDRAW` | 409 | D-06 |
| `WISH_ALREADY_PLEDGED` | 409 | Target wish already pledged, or owner tries to edit/clear a pledged wish |
| `PLEDGE_NOT_YOURS` | 409 | Unpledge by someone who is not the pledger |
| `NOT_ENOUGH_PARTICIPANTS` | 422 | Draw with < 3 ACTIVE members (D-24) |
| `NO_VALID_MATCHING` | 422 | Exclusions make a perfect matching impossible. Generic message only (D-24) |
| `RATE_LIMITED` | 429 | API Gateway throttle |
| `INTERNAL_ERROR` | 500 | Unhandled error, or draw validation failed (D-22). Message is generic; only `requestId` helps. |

## 3. Route summary

Legend: **P2** = Part 2 implements · **P4** = Part 4 implements · **O** = organizer only.

| # | Route | Impl | Allowed group status | Purpose |
|---|---|---|---|---|
| 1 | `POST /groups` | P2 | – | Create group (caller becomes organizer + member) |
| 2 | `GET /groups` | P2 | – | My groups |
| 3 | `GET /groups/{id}` | P2 | any | Group details |
| 4 | `POST /groups/{id}/join` | P2 | OPEN | Join with invite code |
| 5 | `GET /groups/{id}/members` | P2 | any | ACTIVE members, privacy-safe |
| 6 | `GET /groups/{id}/me` | P2 | any | My own wishlist/exclusions/wish |
| 7 | `PUT /groups/{id}/settings` **O** | P2 | OPEN | Name / budget |
| 8 | `POST /groups/{id}/invite` **O** | P2 | OPEN | Rotate invite token |
| 9 | `PUT /groups/{id}/wishlist` | P2 | not COMPLETED | Replace my wishlist |
| 10 | `PUT /groups/{id}/exclusions` | P2 | OPEN | Replace my exclusions |
| 11 | `PUT /groups/{id}/wish` | P2 | not COMPLETED | My wish **or** pledge/unpledge |
| 12 | `GET /groups/{id}/wishes` | P2 | any | Others' wishes |
| 13 | `GET /groups/{id}/kindness` | P2 | any | My completed challenge ids |
| 14 | `POST /groups/{id}/kindness` | P2 | any | Mark a challenge done |
| 15 | `POST /groups/{id}/draw` **O** | P4 | OPEN | Compute + save draw |
| 16 | `GET /groups/{id}/integrity` | P4 | any | Integrity report |
| 17 | `GET /groups/{id}/reveal` | P4 | DRAWN, REVEALING, COMPLETED | My recipient (**side effect: freezes**, D-53) |
| 18 | `POST /groups/{id}/withdraw` | P4 | any | Leave group |
| 19 | `GET /groups/{id}/rescue-tasks` **O** | P4 | any | Rescue tasks |
| 20 | `POST /groups/{id}/rescue-tasks/{taskId}/resolve` **O** | P4 | any | Mark handled (idempotent) |
| 21 | `POST /groups/{id}/complete` **O** | P4 | REVEALING | Finish exchange |
| 22 | `PUT /groups/{id}/delivery-preferences` | P2 | any | Save or clear opt-in delivery preferences or organizer contact |
| 23 | `PUT /groups/{id}/gift-progress` | P2 | REVEALING | Update caller's gift progress or receipt |
| 24 | `PUT /groups/{id}/kindness` | P2 | OPEN, DRAWN, REVEALING | Edit caller's private list |
| 25 | `DELETE /groups/{id}` **O** | P3 | COMPLETED | Permanently delete the exchange |

There is **no** route that lists assignments. Adding one is forbidden (test-enforced by Part 4/Part 3).

## 4. Group routes

**Group object** (`GET /groups/{id}`, and inside create response)
```json
{
  "groupId": "9f3a1c2b7d4e8a10",
  "groupName": "Hostel Secret Santa",
  "budgetMin": 300, "budgetMax": 500,
  "status": "OPEN",
  "drawVersion": 0,
  "revealStartedAt": null,
  "createdAt": "2026-12-18T10:15:00Z",
  "isOrganizer": true,
  "memberCount": 5,
  "openRescueTasks": 0
}
```
`openRescueTasks` is present only for the organizer. Never returned: `inviteCodeHash`, `inputVersion`, `integrityReport`, `rescueTasks`, `ownerSub`.

**`POST /groups`** body `{ "groupName", "budgetMin", "budgetMax", "displayName", "exchangeDate"? }` → **201**
`{ "data": { "group": <Group>, "inviteToken": "9f3a1c2b7d4e8a10.K7M2Q9XW4B" } }` — token shown **once** (D-01). Creates the Groups item and the organizer's Members item in one transaction.

**`GET /groups`** → `{ "data": { "groups": [ { "groupId", "groupName", "status", "isOrganizer" } ] } }` (ACTIVE memberships only, via GSI1).

**`POST /groups/{id}/join`** body `{ "inviteCode": "K7M2Q9XW4B", "displayName": "Asha" }` → `{ "data": { "group": <Group> } }`.
Frontend splits the invite token at its single `.`: left = path `{id}`, right = `inviteCode`. Failure of any kind before the code is verified ⇒ `INVALID_INVITE`. After a valid code: `GROUP_NOT_OPEN`, `ALREADY_MEMBER`, `GROUP_FULL`. Write is a transaction: Put member (`attribute_not_exists`) + Update group (`status = OPEN`, `inputVersion + 1`) (D-02).

**`PUT /groups/{id}/settings`** **O**, body any of `groupName`, `budgetMin`, `budgetMax`, `exchangeDate` → `{ "data": { "group": <Group> } }`. Optional `exchangeDate` is a valid `YYYY-MM-DD` date or `null` to clear it. Group and reveal responses include it when set.

**`POST /groups/{id}/invite`** **O** → `{ "data": { "inviteToken": "…" } }` (old token invalid immediately, D-45).

## 5. Members, me, wishlist, exclusions

**`GET /groups/{id}/members`** → ACTIVE members only (D-50, D-62)
```json
{ "data": { "members": [
  { "memberRef": "a1b2c3d4e5f60718", "displayName": "Asha", "isOrganizer": true,
    "isMe": true, "hasWishlist": true, "hasExclusions": false }
] } }
```

**`GET /groups/{id}/me`** → caller's own private data
```json
{ "data": { "memberRef": "…", "displayName": "Asha", "isOrganizer": true,
  "wishlist": ["books", "hoodie"],
  "exclusions": ["<memberRef>"],
  "winterWish": { "text": "Warm socks", "status": "OPEN", "createdAt": "…" } } }
```
`winterWish` is `null` if none. `status` is `OPEN` or `PLEDGED` (never shows who pledged).

**`PUT /groups/{id}/wishlist`** body `{ "items": ["books", "chocolate"] }` → `{ "data": { "wishlist": [...] } }` (replaces whole list; trimmed; empty strings rejected).

**`PUT /groups/{id}/delivery-preferences`** accepts `{ "preferences": { "method": "HOST", "instructions": "Meet at reception" } }` or `{ "preferences": null }` to clear. Methods are `HOST`, `MEET`, `COURIER`; instructions are optional, at most 240 characters. `MEET` and `COURIER` also accept an optional `address` of up to 240 characters. Returns `{ "deliveryPreferences": <preferences> | null }`. The caller's `/me` includes this field once saved. Only the matched giver's explicit `/reveal` may return the recipient's saved preferences.

The organizer may instead send `{ "organizerContact": "..." }` (1–160 characters) or `{ "organizerContact": null }` to clear. Returns `{ "organizerContact": "..." | null }`. Only the organizer may write it. When shared, active members see it on the organizer's `/members` entry. It is never populated from Cognito automatically.

**`PUT /groups/{id}/gift-progress`** accepts exactly `{ "status": "PLANNING" | "PURCHASED" | "DELIVERED" }` or `{ "received": true | false }` during `REVEALING`. The response contains `giftProgress` or `giftReceived` respectively. The recipient sees the giver's self-reported status as `incomingGiftProgress` on their own `/me`. A matched giver's explicit reveal includes `recipient.giftReceived: true` when confirmed. No sender identity is shared with the recipient, and progress is not listed to the organizer. The caller's `/me` also returns `matchRevealed` to restore an already opened match.

**`PUT /groups/{id}/exclusions`** body `{ "excludedMemberRefs": ["<memberRef>"] }` → `{ "data": { "exclusions": ["<memberRef>"] } }`
Directed (D-52). Refs must be ACTIVE members other than self, unique, ≤ 10. Transaction: Update my member item + Update group (`status = OPEN`, `inputVersion + 1`).

## 6. Draw, integrity, reveal (Part 4)

**`POST /groups/{id}/draw`** **O**, empty body → `{ "data": { "drawVersion": 1, "status": "DRAWN", "integrityReport": <Report> } }`
Errors: `FORBIDDEN`, `GROUP_NOT_OPEN`, `NOT_ENOUGH_PARTICIPANTS`, `NO_VALID_MATCHING`, `DRAW_CONFLICT`, `INTERNAL_ERROR` (validation failure).

**Integrity report (D-25)** — booleans only, never a pair:
```json
{ "drawVersion": 1, "generatedAt": "2026-12-18T11:00:00Z", "participantCount": 5,
  "checks": { "noSelfAssignments": true, "exclusionsRespected": true,
              "everyGiverHasOneRecipient": true, "everyRecipientAppearsOnce": true,
              "noPartialAssignments": true, "savedAtomically": true } }
```
**`GET /groups/{id}/integrity`** → `{ "data": { "integrityReport": <Report> | null } }` (any ACTIVE member; `null` before first draw or after invalidation).

**`GET /groups/{id}/reveal`** (D-26, D-53) → 
```json
{ "data": { "drawVersion": 1, "recipientWithdrawn": false,
  "recipient": { "displayName": "Ravi", "wishlist": ["stationery"], "winterWishText": "Hot chocolate" },
  "budgetMin": 300, "budgetMax": 500 } }
```
If `recipientWithdrawn` is true, `wishlist` is `[]` and `winterWishText` is `null`. Idempotent. Reads only the row keyed by the caller's `sub`. First successful call freezes the draw (`DRAWN → REVEALING`) **before** responding (D-13). **The UI must call it only after an explicit tap** (D-53). Errors: `NOT_DRAWN`, `NOT_FOUND` (withdrawn / no assignment).
The recipient object also includes `deliveryPreferences` when the active recipient has opted in. Withdrawn recipients' preferences are never returned.

## 7. Withdraw, rescue, complete (Part 4)

**`POST /groups/{id}/withdraw`** empty body → `{ "data": { "outcome": "...", "groupStatus": "...", "drawVersion": n } }`

| Status when called | `outcome` | Effect |
|---|---|---|
| `OPEN` | `REMOVED_BEFORE_DRAW` | Member → `WITHDRAWN`, `inputVersion + 1` (D-29) |
| `DRAWN`, valid redraw exists | `REDRAWN` | One transaction: withdraw + new full matching + `drawVersion + 1` + new report |
| `DRAWN`, no valid redraw | `DRAW_INVALIDATED` | Withdraw, delete all assignments, status → `OPEN`, `drawVersion + 1`, report `null` (D-12) |
| `REVEALING` | `FROZEN_RESCUE_CREATED` | Withdraw only; assignments untouched; rescue tasks created (D-11, D-30) |

`COMPLETED` → `LEFT_COMPLETED` for any active member, including the organizer. Before completion, organizer withdrawal remains prohibited.

**Rescue task** (D-30): `{ "taskId": "t_8f2c…", "type": "ORPHANED_RECIPIENT", "recipientDisplayName": "Meera", "status": "OPEN", "createdAt": "…", "resolvedAt": null }`
**`GET /groups/{id}/rescue-tasks`** **O** → `{ "data": { "tasks": [ … ] } }` · **`POST …/rescue-tasks/{taskId}/resolve`** **O** → `{ "data": { "task": {…} } }` (idempotent).
**`POST /groups/{id}/complete`** **O** → `{ "data": { "status": "COMPLETED" } }`.

## 8. Winter Warmth wishes (Part 2)

**`PUT /groups/{id}/wish`** — body is **exactly one** of:
- `{ "text": "Warm socks" }` or `{ "text": null }` → set / clear **my** wish → `{ "data": { "winterWish": {…}|null } }`. Editing or clearing a `PLEDGED` wish → `WISH_ALREADY_PLEDGED`.
- `{ "memberRef": "<ref>", "pledge": true|false }` → pledge / unpledge **another** member's wish → `{ "data": { "memberRef": "<ref>", "status": "PLEDGED"|"OPEN", "pledgedByMe": true|false } }`.
Both keys present, neither present, or extra keys ⇒ `VALIDATION_ERROR`. Pledge uses a conditional update (`winterWish.status = OPEN`); unpledge requires `pledgedBySub = caller` (D-14).

**`GET /groups/{id}/wishes`** → other ACTIVE members' wishes only (D-33):
`{ "data": { "wishes": [ { "memberRef", "displayName", "text", "status": "OPEN"|"PLEDGED", "pledgedByMe": false } ] } }`

## 9. Kindness (Part 2)

The catalog below supplies the initial private list. Members may edit their own list.

| id | Title |
|---|---|
| `kc-01` | Send a warm message to someone far from home |
| `kc-02` | Write a handwritten winter card |
| `kc-03` | Check in on someone who lives alone |
| `kc-04` | Donate a warm item (blanket, sweater, socks) |
| `kc-05` | Share a hot drink with someone |
| `kc-06` | Give a sincere compliment |
| `kc-07` | Help a neighbour or stranger with something small |
| `kc-08` | Thank someone who made your winter easier |

**`POST /groups/{id}/kindness`** body `{ "challengeId": "kc-03" }` returns `challengeId`, `completed` and `kindnessCompleted` in the data envelope. Repeating a completion is safe.
**`GET /groups/{id}/kindness`** returns `challenges` with `challengeId`, `text` and `completed`, plus `completedChallengeIds` and `version` for the caller only.
**`PUT /groups/{id}/kindness`** accepts `{ "tasks": [{ "id": "kc-03", "title": "Check in" }], "version": 0 }` and returns the updated list in the GET format. Custom IDs use `custom-` followed by 32 lowercase hex characters. Lists allow up to 50 tasks of 1–120 characters. Stale versions return 409 `KINDNESS_CONFLICT`.

**`DELETE /groups/{id}`** permanently deletes a completed group and its member and assignment records. Only the organizer may delete it. Cleanup can be retried by the organizer if interrupted.

## 10. DynamoDB schema (Part 3 creates, Parts 2/4 use)

Billing on-demand; PITR prod only; no TTL (D-47). Names via env vars (D-09). **No `Scan` anywhere** (D-38).

| Env var | Prod name | Dev name |
|---|---|---|
| `GROUPS_TABLE` | `WarmWishGroups` | `WarmWishGroups-dev` |
| `MEMBERS_TABLE` | `WarmWishMembers` | `WarmWishMembers-dev` |
| `ASSIGNMENTS_TABLE` | `WarmWishAssignments` | `WarmWishAssignments-dev` |

**Groups** — PK `groupId` (S). Attributes: `ownerSub`, `groupName`, `inviteCodeHash`, `budgetMin`, `budgetMax`, `status` (`OPEN|DRAWN|REVEALING|COMPLETED`), `drawVersion` (N, 0), `inputVersion` (N, 0), `revealStartedAt` (S|NULL), `createdAt`, `integrityReport` (M|NULL), `rescueTasks` (L of M; shape in §7).

**Members** — PK `groupId` (S), SK `userSub` (S). Attributes: `displayName`, `wishlist` (L of S), `exclusions` (L of S — **subs** internally), `memberStatus` (`ACTIVE|WITHDRAWN`), `joinedAt`, `winterWish` (M|NULL: `{text, status, createdAt, pledgedBySub?}`), `kindnessCompleted` (L of S), `GSI1PK` = `USER#<sub>`, `GSI1SK` = `GROUP#<groupId>`.
Optional `deliveryPreferences` (M|NULL: `{method, instructions, address?}`) and `organizerContact` (S|NULL, organizer only) hold explicitly shared handover information.
Optional `giftProgress` and `incomingGiftProgress` (S), `giftReceived` (BOOL), and `matchRevealedVersion` (N) record self-reported progress, receipt, and the revealed draw version. Groups may store `exchangeDate` (S|NULL).
**GSI1** — PK `GSI1PK`, SK `GSI1SK`, projection `INCLUDE` (`groupId`, `memberStatus`).

**Assignments** (confidential) — PK `groupId` (S), SK `giverSub` (S). Attributes: `recipientSub`, `drawVersion`, `createdAt`. Only `services/assignments_store.py` (Part 4) may touch this table.

## 11. Backend module contracts (Part 2 provides in M0; Part 4 consumes — D-65)

```python
# services/errors.py
class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, details: dict | None = None): ...

# services/responses.py
def ok(data: dict, status: int = 200) -> dict: ...        # Lambda proxy response {"statusCode","headers","body"}

# services/context.py
@dataclass(frozen=True)
class RequestContext:
    sub: str; route_key: str; request_id: str
    path_params: dict[str, str]; query: dict[str, str]; body: dict   # body = {} when absent
    @property
    def group_id(self) -> str: ...

# services/authorization.py  — implements D-48 steps 2-5 once
@dataclass(frozen=True)
class GroupAccess:
    group: dict          # raw Groups item
    member: dict         # caller's raw Members item
    is_organizer: bool
def load_group_access(ctx: RequestContext, *, organizer_only: bool = False,
                      allowed_statuses: set[str] | None = None,
                      consistent: bool = False) -> GroupAccess: ...
    # raises ApiError 404 / 403 / 409 (GROUP_NOT_OPEN if allowed_statuses == {"OPEN"} else INVALID_GROUP_STATE)

# services/database.py
def table_names() -> dict[str, str]                      # keys: groups, members, assignments
def client()                                             # low-level boto3 dynamodb client (for transactions)
def get_group(group_id: str, consistent: bool = False) -> dict | None
def get_member(group_id: str, sub: str, consistent: bool = False) -> dict | None
def list_members(group_id: str, consistent: bool = False) -> list[dict]   # all statuses; Query by PK
def now_iso() -> str
def new_id(prefix: str = "") -> str

# services/refs.py
def member_ref(group_id: str, sub: str) -> str

# services/logging.py
def log_event(*, request_id, route_key, status, duration_ms, error_code=None) -> None   # only allowed fields (D-35)
```
Items returned by `get_*` / `list_members` are plain Python dicts (deserialized; `Decimal` converted to `int`).

```python
# services/matching.py (Part 4) — pure, no boto3 (D-21, D-22)
class MatchingError(Exception): ...
class InvalidMatchingInput(MatchingError, ValueError): ...   # duplicate ids, <2 participants
class NoValidMatching(MatchingError): ...

def compute_matching(participants: Sequence[str],
                     exclusions: Mapping[str, Collection[str]],   # giver -> recipients they must NOT give to
                     rng: random.Random | None = None) -> dict[str, str]:   # giver -> recipient
    ...   # default rng = secrets.SystemRandom(); ids in exclusions not in participants are ignored

def validate_matching(participants, exclusions, assignment) -> dict[str, bool]:
    ...   # keys: noSelfAssignments, exclusionsRespected, everyGiverHasOneRecipient, everyRecipientAppearsOnce, allPassed
```

## 12. Lambda entry and route table (Part 2 owns `app.py`)

HTTP API payload v2. `lambda_handler(event, context)` dispatches on `event["routeKey"]` (e.g. `"POST /groups/{id}/draw"`) using lazy `"module:function"` strings (D-17). Every handler is `def fn(ctx: RequestContext) -> dict` returning `ok(...)`; raise `ApiError` for errors.

| routeKey | Handler |
|---|---|
| `POST /groups` | `handlers.groups:create_group` |
| `GET /groups` | `handlers.groups:list_groups` |
| `GET /groups/{id}` | `handlers.groups:get_group` |
| `PUT /groups/{id}/settings` | `handlers.groups:update_settings` |
| `POST /groups/{id}/invite` | `handlers.groups:rotate_invite` |
| `POST /groups/{id}/join` | `handlers.members:join_group` |
| `GET /groups/{id}/members` | `handlers.members:list_members` |
| `GET /groups/{id}/me` | `handlers.me:get_me` |
| `PUT /groups/{id}/wishlist` | `handlers.wishlist:put_wishlist` |
| `PUT /groups/{id}/delivery-preferences` | `handlers.delivery:put_delivery` |
| `PUT /groups/{id}/gift-progress` | `handlers.gift_progress:put_gift_progress` |
| `PUT /groups/{id}/exclusions` | `handlers.exclusions:put_exclusions` |
| `PUT /groups/{id}/wish` | `handlers.wish:put_wish` |
| `GET /groups/{id}/wishes` | `handlers.wish:get_wishes` |
| `GET /groups/{id}/kindness` | `handlers.kindness:get_kindness` |
| `PUT /groups/{id}/kindness` | `handlers.kindness:put_kindness` |
| `DELETE /groups/{id}` | `handlers.delete_group:delete_group` |
| `POST /groups/{id}/kindness` | `handlers.kindness:post_kindness` |
| `POST /groups/{id}/draw` | `handlers.draw:handle_draw` |
| `GET /groups/{id}/integrity` | `handlers.draw:get_integrity` |
| `GET /groups/{id}/reveal` | `handlers.reveal:handle_reveal` |
| `POST /groups/{id}/withdraw` | `handlers.withdraw:handle_withdraw` |
| `GET /groups/{id}/rescue-tasks` | `handlers.lifecycle:list_rescue_tasks` |
| `POST /groups/{id}/rescue-tasks/{taskId}/resolve` | `handlers.lifecycle:resolve_rescue_task` |
| `POST /groups/{id}/complete` | `handlers.lifecycle:complete_group` |

Unknown routeKey ⇒ 404 `NOT_FOUND`. Any non-`ApiError` exception ⇒ 500 `INTERNAL_ERROR` (log `errorCode` only).

## 13. Environment variables

**Frontend (Vite, public by nature — no secrets):** `VITE_API_URL`, `VITE_COGNITO_USER_POOL_ID`, `VITE_COGNITO_CLIENT_ID`, `VITE_AWS_REGION=ap-south-1`, `VITE_USE_MOCK` (`true`/`false`).
**Lambda:** `GROUPS_TABLE`, `MEMBERS_TABLE`, `ASSIGNMENTS_TABLE`, `STAGE` (`dev|prod`).

## 14. Group status rules (summary; full diagram in `architecture.md`)

`OPEN → DRAWN → REVEALING → COMPLETED`, plus `DRAWN → OPEN` only via D-12 fallback (D-28). Every transition is a conditional write on the current status. After `REVEALING` begins, assignment rows are never rewritten or deleted.
