# Part 4 — Matching, draw, reveal, withdrawal, QA

**Mission:** the most important feature: a provably correct, private, atomic Secret Santa — plus the withdrawal edge cases and the tests that prove it under concurrency.

## 0. Read first
`AGENTS.md` → `docs/CONTEXT.md` → `DECISIONS.md` → `architecture.md` (§5–§9 are yours) → `INTERFACES.md` (§6, §7, §10–§12) → `AGENT_RULES.md` → this file.
Decisions that govern you: D-02, D-05, D-06, D-11, D-12, D-13, D-21–D-32, D-47, D-48, D-53, D-65.

## 1. Ownership
- **You own:** `backend/handlers/{draw,reveal,withdraw,lifecycle}.py`, `backend/services/{matching,draw_service,assignments_store}.py`, `backend/tests/{matching,draw,e2e}/**` (add `tests/draw/conftest.py` for your own fixtures).
- **Part 2 owns everything else in `backend/`.** Import their modules (`INTERFACES.md` §11); do not edit them. Need a helper change → Issue `needs-p2`.
- **You must not touch:** `frontend/**`, `infrastructure/**`, `.github/**`, README.
- **Only `assignments_store.py` may read or write the Assignments table** (see §6). No other module may import `ASSIGNMENTS_TABLE`.

## 2. Start immediately (no dependencies): `services/matching.py`
Pure Python — no boto3, no I/O, no globals (D-21).

```python
class MatchingError(Exception): ...
class InvalidMatchingInput(MatchingError, ValueError): ...   # duplicate ids, < 2 participants
class NoValidMatching(MatchingError): ...

def compute_matching(participants, exclusions, rng=None) -> dict[str, str]: ...
def validate_matching(participants, exclusions, assignment) -> dict[str, bool]: ...
```

**Algorithm (reference — Kuhn's augmenting paths, randomised):**
```python
import secrets

def compute_matching(participants, exclusions, rng=None):
    rng = rng or secrets.SystemRandom()
    ids = list(participants)
    if len(ids) < 2 or len(set(ids)) != len(ids):
        raise InvalidMatchingInput("need >= 2 unique participants")
    allowed = {}
    for giver in ids:
        banned = set(exclusions.get(giver, ())) | {giver}        # directed (D-52); unknown ids harmless
        cands = [r for r in ids if r not in banned]
        rng.shuffle(cands)                                        # random candidate order
        allowed[giver] = cands
    givers = ids[:]; rng.shuffle(givers)                          # random giver order
    giver_of = {}                                                 # recipient -> giver

    def try_assign(g, seen):
        for r in allowed[g]:
            if r in seen: continue
            seen.add(r)
            if r not in giver_of or try_assign(giver_of[r], seen):
                giver_of[r] = g
                return True
        return False

    for g in givers:
        if not try_assign(g, set()):
            raise NoValidMatching("no perfect matching exists")
    return {g: r for r, g in giver_of.items()}
```
`validate_matching` must **not** reuse the matcher's internals (D-22). It returns `{noSelfAssignments, exclusionsRespected, everyGiverHasOneRecipient, everyRecipientAppearsOnce, allPassed}`: same key set as participants; values form a permutation of participants; no `g == r`; no `r in exclusions[g]`.
Document in a docstring that augmenting-path choice with shuffled orders is random but not guaranteed uniform over all perfect matchings (acceptable for MVP).

### Tests (`tests/matching/`) — all required
1. Two-person valid configuration (A↔B).
2. Normal group of five.
3. Large group (40) completes and validates.
4. Everyone excludes one particular person ⇒ `NoValidMatching`.
5. Everyone excludes everyone ⇒ `NoValidMatching`.
6. **Directed** exclusions: A excludes B but B→A still allowed (assert both outcomes reachable).
7. Duplicate ids ⇒ `InvalidMatchingInput`.
8. Empty / missing exclusions.
9. No valid perfect matching despite each person having candidates (Hall's condition violated, e.g. 3 people where two can only give to the same one).
10. Property test: 200+ random instances (seeded `random.Random`) — result passes `validate_matching`; and if brute force finds a perfect matching for small n (≤ 6) then `compute_matching` must also succeed.
11. `validate_matching` itself rejects hand-crafted bad assignments (self, excluded, duplicate recipient, missing giver).
12. Injected `rng` makes results reproducible; default rng is `secrets.SystemRandom`.

## 3. Draw — `handlers/draw.py: handle_draw`, `get_integrity`; helpers in `services/draw_service.py`

**Flow (D-23, D-24, architecture §6):**
1. `load_group_access(ctx, organizer_only=True, allowed_statuses={"OPEN"}, consistent=True)`.
2. Read members (`list_members(..., consistent=True)`), ACTIVE only; remember `inputVersion` from the group item. `< 3` ⇒ 422 `NOT_ENOUGH_PARTICIPANTS`.
3. Build `exclusions` map `giverSub → set(recipientSub)` from members' stored subs.
4. `compute_matching` → `NoValidMatching` ⇒ 422 `NO_VALID_MATCHING` with a **generic** message (never names anyone, D-24).
5. `validate_matching` → `allPassed` must be true else 500 `INTERNAL_ERROR`, **save nothing** (D-22).
6. Build the integrity report (`INTERFACES.md` §6): the four validated checks + `noPartialAssignments = (len(assignment) == participantCount)` + `savedAtomically = True` (true only because it is written in the same transaction, D-25).
7. **One `TransactWriteItems`**: `Put` per assignment (`groupId, giverSub, recipientSub, drawVersion = new, createdAt`) + `Update` group: `SET #s = :drawn, drawVersion = drawVersion + :1, integrityReport = :r` with `ConditionExpression: #s = :open AND inputVersion = :iv` (and `drawVersion = :dv`).
8. `TransactionCanceledException` ⇒ 409 `DRAW_CONFLICT` (safe to retry). Success ⇒ 200 `{drawVersion, status:"DRAWN", integrityReport}`.
9. Max actions 41 (≤ 100 limit). Never log pairs or subs.

`get_integrity`: any ACTIVE member, any status → `{integrityReport}` (may be `null`).

## 4. Reveal — `handlers/reveal.py: handle_reveal` (D-13, D-26, D-27, D-53)
1. `load_group_access(ctx, allowed_statuses={"DRAWN","REVEALING","COMPLETED"})`; status `OPEN` ⇒ 409 `NOT_DRAWN` (map before the generic status error — handle `OPEN` explicitly).
2. `assignments_store.get_own(group_id, ctx.sub)` → the **only** key ever used is the caller's `sub`. Missing ⇒ 404 `NOT_FOUND`.
3. If group `status == DRAWN`: conditional Update → `REVEALING`, `revealStartedAt = if_not_exists(revealStartedAt, :now)`, condition `status IN (DRAWN, REVEALING) AND drawVersion = :assignmentVersion`. If it fails, re-read group + assignment once and retry (a redraw may have raced); still failing ⇒ `DRAW_CONFLICT`.
4. **Only after the freeze succeeds**, read the recipient's member item and respond: `{drawVersion, recipientWithdrawn, recipient:{displayName, wishlist, winterWishText}, budgetMin, budgetMax}`. If the recipient is `WITHDRAWN`: `recipientWithdrawn=true`, `wishlist=[]`, `winterWishText=null`.
5. Idempotent: repeated calls produce the same answer and perform no state change once `REVEALING`. Never return `sub`s, exclusions or other assignments.

## 5. Withdraw — `handlers/withdraw.py: handle_withdraw` (D-06, D-11, D-12, D-29, D-30, D-32)
Authorization: ACTIVE member (withdrawn/non-member ⇒ 404); organizer ⇒ 409 `ORGANIZER_CANNOT_WITHDRAW`; `COMPLETED` ⇒ `INVALID_GROUP_STATE`. Then branch on group status; every branch is **one transaction** with conditions; on cancellation re-read and retry up to 3 times (status may have moved, e.g. a reveal froze the draw), then `DRAW_CONFLICT`.

| Status | Transaction | `outcome` |
|---|---|---|
| `OPEN` | Update member `ACTIVE→WITHDRAWN` (cond `memberStatus = ACTIVE`) + Update group (cond `status = OPEN`, `inputVersion + 1`) | `REMOVED_BEFORE_DRAW` |
| `DRAWN`, redraw possible | Update member; compute new matching over the remaining ACTIVE members (consistent read; ignore exclusions pointing at the leaver); validate; Put all new assignments (overwrite same keys); Delete the leaver's old giver row; Update group (cond `status = DRAWN AND drawVersion = :v`) → `drawVersion + 1`, new `integrityReport` | `REDRAWN` |
| `DRAWN`, `< 3` remaining or `NoValidMatching` | Update member; Delete **all** old assignment rows (Query by `groupId`); Update group → `status = OPEN`, `drawVersion + 1`, `integrityReport = NULL`, `inputVersion + 1` | `DRAW_INVALIDATED` |
| `REVEALING` | Update member; Update group (cond `status = REVEALING`) appending rescue tasks. **Do not modify or delete any assignment row.** Create one task per ACTIVE member whose giver is the leaver: `{taskId: new_id("t_"), type:"ORPHANED_RECIPIENT", recipientDisplayName, status:"OPEN", createdAt}` — name only, never the former giver (D-30) | `FROZEN_RESCUE_CREATED` |

Transaction sizing: DRAWN redraw ≤ 39 Puts + 1 Delete + 2 Updates; invalidate ≤ 40 Deletes + 2 Updates; both under 100.
Response: `{outcome, groupStatus, drawVersion}`.
A participant who already revealed must **never** receive a different assignment: the `REVEALING` branch never rewrites rows, and the redraw branches are only reachable while `status = DRAWN` (conditionally).

## 6. `services/assignments_store.py`
The only module that talks to the Assignments table. Suggested API (internal to Part 4): `get_own(group_id, giver_sub)`, `build_put_item(...)`, `build_delete_item(...)`, `query_all_keys_for_group(group_id)` (internal use by draw/withdraw only; never returned to callers). Add a test (§8) that asserts no handler module other than draw/reveal/withdraw imports it.

## 7. Lifecycle — `handlers/lifecycle.py`
- `list_rescue_tasks` (organizer; any status) → `{tasks:[…]}` (INTERFACES §7).
- `resolve_rescue_task` (organizer): find `taskId` in `rescueTasks` (unknown ⇒ 404 `NOT_FOUND`); idempotent; set `status=RESOLVED`, `resolvedAt`. Use a conditional list-element update or a conditional full-list replace guarded by a read value; keep it race-safe.
- `complete_group` (organizer; status must be `REVEALING`, else `INVALID_GROUP_STATE`): conditional `REVEALING → COMPLETED`.

## 8. Tests you own (`tests/draw/`, moto — D-16; helpers from Part 2's `conftest.py`)
**Draw:** success writes exactly n rows and one version bump; report all true; non-organizer 403; non-member 404; status ≠ OPEN ⇒ 409; < 3 members 422; impossible exclusions 422 and **no rows written**; forced validation failure ⇒ 500 and no rows; response/logs contain no pairs.
**Atomicity/races (inject a conflicting write between your read and your transaction):** join during draw; exclusion change during draw; withdraw-on-OPEN during draw ⇒ `DRAW_CONFLICT`, no partial rows; two concurrent draws ⇒ exactly one wins; double reveal; reveal vs redraw (reveal wins ⇒ redraw falls into the frozen branch; redraw wins ⇒ reveal re-reads and serves the new version); simultaneous withdrawals.
**Withdraw:** each of the four branches incl. exclusions pointing at the leaver; invalid redraw reopens group and clears assignments and report; frozen branch leaves every assignment row byte-identical (compare before/after); chain withdrawals produce correct tasks; organizer blocked; withdrawn user gets 404 afterwards; cannot rejoin.
**Privacy:** member A can never obtain B's recipient by changing any path/query/body value; organizer's reveal returns only the organizer's own recipient; a static test iterates the route table of `app.py` and asserts **no** route returns multiple assignments (maintain an allow-list of handler names); only draw/reveal/withdraw import `assignments_store`.
**Lifecycle:** rescue list/resolve permissions and idempotency; complete only from `REVEALING`.

## 9. E2E scenarios (M4, `tests/e2e/`, dev stack, real Cognito users from Part 3)
Helper obtains ID tokens with `admin_initiate_auth` (Part 3 enables the admin password flow on the app client) and calls the deployed API.
1. Happy path with 5 users: create → join → wishlists → exclusions → draw → integrity all true → everyone reveals → each sees a distinct recipient and the recipient set is a permutation (collected only in the test process).
2. Impossible draw (everyone excludes one person) → 422, group still `OPEN`.
3. Withdraw before reveal, redraw valid.
4. Withdraw before reveal, redraw impossible → group `OPEN`, integrity `null`.
5. Withdraw after reveal → rescue task visible to organizer only; giver sees `recipientWithdrawn`.
6. Non-organizer draw → 403; outsider → 404.
Write a short **QA report** (`docs/notes/part-4-notes.md`) with pass/fail, defects by part, and a final regression run before the demo; give Part 3 the numbers/claims for the README "matching engine" and "testing" sections.

## 10. Tasks (tick here; evidence in `docs/notes/part-4-notes.md`)
**M0** — [x] **P4-01** `matching.py` · [x] **P4-02** matching tests (list in §2)
**M1** — [x] **P4-03** `assignments_store.py` + `draw_service.py` helpers (after Part 2's M0 helpers land)
**M2** — [x] **P4-04** `POST /draw` · [x] **P4-05** `GET /integrity` · [x] **P4-06** `GET /reveal` (merged in PR #22; 18 targeted tests and 129 backend tests passed; live X-03 smoke passed on dev)
**M3** — [x] **P4-07** `POST /withdraw` · [x] **P4-08** rescue list/resolve + complete · [x] **P4-09** race tests · [x] **P4-10** privacy/authorization tests
**M4** — [x] **P4-11** E2E scenarios · [x] **P4-12** regression + bug triage

## 11. Acceptance criteria
- `pytest backend/tests/matching backend/tests/draw -q` green (paste output).
- No partial assignments are possible in any failure injection test.
- After first reveal, assignment rows are provably unchanged in every later operation.
- No route, response body or log line exposes a giver→recipient pair except the caller's own recipient on `GET /reveal`.
- All error codes match `INTERFACES.md` §2.

## 12. Hand-offs
- **In:** Part 2's helpers (M0); table schema (INTERFACES §10); dev stack + test users from Part 3.
- **Out:** `matching.py` signatures are already frozen — Part 3's smoke test relies on `draw`/`reveal`; Part 1 consumes `integrity`, `reveal`, `withdraw`, `rescue-tasks`, `complete`; QA report → Part 3.

## 13. Pitfalls
- Use `ConsistentRead=True` for the members/group reads feeding a transaction.
- `Put` replaces an existing item with the same key — good for redraw, but remember to **Delete** the leaver's old giver row.
- DynamoDB transactions cannot contain two actions on the same item (don't Update the group twice).
- Cancellation reasons are positional — map to `DRAW_CONFLICT` vs other errors carefully.
- Don't let validation failure messages include pairs; keep `details` out of 422 responses.
- Don't forget exclusions are stored as **subs** internally while the API speaks `memberRef` (Part 2 converts; you only handle subs).
