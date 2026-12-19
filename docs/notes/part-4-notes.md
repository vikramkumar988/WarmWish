# Part 4 notes

## AI tools used

- Antigravity (Gemini 4 Hydrogen) — P4-01 (`backend/services/matching.py`), P4-02 (`backend/tests/matching/test_matching.py`), and P4-03 (`backend/services/assignments_store.py`, `backend/services/draw_service.py`, `backend/tests/draw/test_draw_helpers.py`).

## Milestone

M1 (`P4-03`) on branch `part4-M1` (building on merged M0 `P4-01` and `P4-02`).

## What was built

| Task | Files | Notes |
|---|---|---|
| P4-01 | `backend/services/matching.py` | Pure-Python Kuhn augmenting-path matcher (`compute_matching`), independent validator (`validate_matching`), `MatchingError`, `InvalidMatchingInput`, `NoValidMatching`. Uses `secrets.SystemRandom` by default and accepts an injected `rng`. |
| P4-02 | `backend/tests/matching/test_matching.py` | 15 test cases covering 2-person, 5-person, 40-person, everyone-excludes-one, everyone-excludes-everyone, directed exclusions, invalid inputs (`<2` or duplicates), empty/unknown exclusions, Hall's condition violation, 250-trial randomized property test with brute-force oracle for `n <= 6`, bad-assignment validation checks, RNG reproducibility, and pure-Python AST check (no `boto3`/`botocore`). |
| P4-03 | `backend/services/assignments_store.py`, `backend/services/draw_service.py`, `backend/tests/draw/test_draw_helpers.py` | Confidential Assignments table accessor (`get_own`, `build_put_item`, `build_delete_item`, `query_all_keys_for_group` projecting keys only), draw orchestration helpers (`active_members`, `build_exclusions_map`, `build_integrity_report`, `compute_and_validate_draw`, `execute_draw_transaction`), and 5 moto/unit tests including atomic conflict rollback and static isolation check. |

## How to test

From the repo root:

```bash
cd backend
.venv/bin/python -m pytest tests/matching tests/draw -v --tb=short
.venv/bin/python -m pytest -q
```

## Evidence

Command (2026-12-18, M1 P4-03):

```text
cd backend && .venv/bin/python -m pytest tests/matching tests/draw -v --tb=short && .venv/bin/python -m pytest -q
```

```text
============================= test session starts ==============================
platform darwin -- Python 3.14.7, pytest-9.2.0, pluggy-1.7.0 -- /Users/abhaykumar/Warm Wish/WarmWish/backend/.venv/bin/python
cachedir: .pytest_cache
rootdir: /Users/abhaykumar/Warm Wish/WarmWish/backend
configfile: pytest.ini
collecting ... 
collected 20 items                                                             

tests/matching/test_matching.py::test_two_person_valid_matching PASSED   [  5%]
tests/matching/test_matching.py::test_normal_group_of_five PASSED        [ 10%]
tests/matching/test_matching.py::test_large_group_of_40_completes_and_validates PASSED [ 15%]
tests/matching/test_matching.py::test_everyone_excludes_one_person_raises_no_valid_matching PASSED [ 20%]
tests/matching/test_matching.py::test_everyone_excludes_everyone_raises_no_valid_matching PASSED [ 25%]
tests/matching/test_matching.py::test_directed_exclusions_allow_reverse_and_reach_both_outcomes PASSED [ 30%]
tests/matching/test_matching.py::test_invalid_participants_raise_invalid_matching_input[participants0] PASSED [ 35%]
tests/matching/test_matching.py::test_invalid_participants_raise_invalid_matching_input[participants1] PASSED [ 40%]
tests/matching/test_matching.py::test_invalid_participants_raise_invalid_matching_input[participants2] PASSED [ 45%]
tests/matching/test_matching.py::test_invalid_participants_raise_invalid_matching_input[participants3] PASSED [ 50%]
tests/matching/test_matching.py::test_empty_missing_and_unknown_exclusions PASSED [ 55%]
tests/matching/test_matching.py::test_halls_condition_violated_despite_nonempty_candidates PASSED [ 60%]
tests/matching/test_matching.py::test_randomized_property_250_instances_with_bruteforce_oracle PASSED [ 65%]
tests/matching/test_matching.py::test_validate_matching_rejects_handcrafted_bad_assignments PASSED [ 70%]
tests/matching/test_matching.py::test_injected_rng_is_reproducible_and_module_is_pure PASSED [ 75%]
tests/draw/test_draw_helpers.py::test_assignments_store_put_get_own_query_keys_and_delete PASSED [ 80%]
tests/draw/test_draw_helpers.py::test_only_assignments_store_and_database_reference_assignments_table PASSED [ 85%]
tests/draw/test_draw_helpers.py::test_active_members_and_build_exclusions_map PASSED [ 90%]
tests/draw/test_draw_helpers.py::test_compute_and_validate_draw_errors_and_success PASSED [ 95%]
tests/draw/test_draw_helpers.py::test_execute_draw_transaction_commits_atomically_and_detects_conflict PASSED [100%]

============================== 20 passed in 1.28s ==============================
.........................................................                [100%]
57 passed in 1.04s
```

## What others need

- `compute_matching` and `validate_matching` match the frozen signatures in `docs/INTERFACES.md` §11.
- `assignments_store.py` and `draw_service.py` are ready for M2 (`handlers/draw.py`, `handlers/reveal.py`) and M3 (`handlers/withdraw.py`).
- P4-07 onward (withdrawal, rescue, and lifecycle work) remains for M3.

## M2 — draw, integrity, and reveal (P4-04–P4-06)

Implemented on branch `part-4/p4-m2-draw-reveal`, based on `main` after P2-09/P2-10 were merged.

| Task | Files | Notes |
|---|---|---|
| P4-04 | `backend/handlers/draw.py` | Organizer-only draw while the group is OPEN; uses consistent member reads, validates a complete matching, then delegates the assignments and group transition to the existing single DynamoDB transaction. Stale input/draw versions return `DRAW_CONFLICT`. |
| P4-05 | `backend/handlers/draw.py` | Any ACTIVE member can read the integrity report. The response is allow-listed to the six public checks and contains no assignment mapping; before draw or after invalidation it is `null`. |
| P4-06 | `backend/handlers/reveal.py` | Reads only the caller’s own assignment. First reveal conditionally freezes DRAWN→REVEALING before returning the recipient; a raced redraw causes one consistent reread/retry. Withdrawn recipients expose no wishlist or Winter Wish text. |
| Tests | `backend/tests/draw/test_draw_handlers.py`, `backend/tests/draw/test_reveal_handlers.py` | Covers atomic success/rollback, organizer and membership authorization, impossible draws, report privacy, reveal privacy/idempotency, withdrawn recipient privacy, missing assignments, and redraw/reveal race recovery. |

### Verification evidence (2026-12-19)

From `backend` using Python 3.12:

```text
python -m pytest tests/draw -q
18 passed in 18.57s

python -m pytest -q
129 passed in 80.45s
```

The M2 five-user dev-stack checkpoint (create → join → draw → reveal) still requires a live-stack smoke run; these local tests use moto and do not claim that deployment checkpoint is complete.

## M3 — withdraw, lifecycle, race, and privacy tests (P4-07–P4-10)

Implemented on branch `part-4-M3`, based on `main` (`39be80a`).

| Task | Files | Notes |
|---|---|---|
| P4-07 | `backend/handlers/withdraw.py`, `backend/tests/draw/test_withdraw_handlers.py` | Handles all 4 withdrawal branches (`REMOVED_BEFORE_DRAW` in `OPEN`, `REDRAWN` in `DRAWN` ignoring exclusions pointing at leaver, `DRAW_INVALIDATED` fallback when `< 3` remaining or `NoValidMatching`, and `FROZEN_RESCUE_CREATED` in `REVEALING` leaving all assignment rows untouched and creating `ORPHANED_RECIPIENT` tasks for active recipients only). Retries up to 3 times on `TransactionCanceled`, blocks organizer (`409 ORGANIZER_CANNOT_WITHDRAW`), blocks `COMPLETED` (`409 INVALID_GROUP_STATE`), and confirms withdrawn users get `404 NOT_FOUND` and cannot rejoin (`409 ALREADY_MEMBER`). |
| P4-08 | `backend/handlers/lifecycle.py`, `backend/tests/draw/test_lifecycle_handlers.py` | Implements organizer-only `list_rescue_tasks`, idempotent race-safe `resolve_rescue_task`, and conditional `complete_group` (`REVEALING -> COMPLETED`). |
| P4-09 | `backend/tests/draw/test_race_conditions.py` | Covers join/exclusions/withdraw-on-OPEN racing a draw (`409 DRAW_CONFLICT`, zero partial rows), two concurrent draws, double reveal recovery, reveal vs redraw (reveal wins and freezes assignments), and simultaneous withdrawals in `REVEALING` preserving both rescue tasks. |
| P4-10 | `backend/tests/draw/test_privacy_and_authz.py` | Covers `GET /reveal` tamper resistance (query/body/path overrides ignored), organizer reveal scoping, static `app.ROUTES` check (no list-assignments route), static `assignments_store` import isolation, and `401`/`404`/`403` enforcement across all 7 Part 4 routes via `app.lambda_handler`. |

### Verification evidence (2026-12-19, M3 P4-07–P4-10)

From `backend`:

```text
.venv/bin/python -m pytest tests/matching tests/draw -v --tb=short
61 passed in 4.52s

.venv/bin/python -m pytest -q
157 passed in 10.61s
```

## M4 — E2E scenarios, regression, and QA report (P4-11–P4-12)

Implemented on branch `part-4-M4` (`part4-M4`), based on `main` (`f59d23a`).

| Task | Files | Notes |
|---|---|---|
| P4-11 | `backend/tests/e2e/test_e2e_scenarios.py` | Implements all 6 E2E scenarios: (1) 5-user happy path create → join → wishlists → directed exclusion → draw → integrity → reveal permutation, (2) impossible draw → `422 NO_VALID_MATCHING` & group stays `OPEN`, (3) withdraw before reveal → `REDRAWN` (`drawVersion=2`), (4) withdraw before reveal with `< 3` remaining → `DRAW_INVALIDATED` (`OPEN`, `integrityReport: null`), (5) withdraw after reveal → `FROZEN_RESCUE_CREATED`, organizer-only rescue task, `recipientWithdrawn: true` for affected giver, task resolve & `COMPLETED`, (6) non-organizer draw → `403`, outsider → `404`. Supports both offline `app.lambda_handler` + moto mode (default) and live dev stack mode (`WARMWISH_E2E_LIVE=1` using Cognito `admin_initiate_auth`). |
| P4-12 | `backend/tests/draw/test_race_conditions.py`, `docs/notes/part-4-notes.md` | Ran full backend regression suite and triaged defects by part. |

### QA Report & Bug Triage

- **Pass / Fail summary (2026-12-19):**
  - `tests/e2e`: **6 passed, 0 failed** (executed in-process via `app.lambda_handler` + moto because the `warmwish` AWS profile is not configured on this machine; live-stack run command: `WARMWISH_E2E_LIVE=1 AWS_PROFILE=warmwish pytest tests/e2e -v`).
  - `tests/matching` + `tests/draw`: **61 passed, 0 failed** (4.50s).
  - Full backend regression (`pytest -q`): **187 passed, 0 failed** (14.79s).
- **Defects by part:**
  - **Part 1:** None observed from backend contracts.
  - **Part 2:** None observed in M4 E2E integration (`groups`, `members`, `me`, `wishlist`, `exclusions`, `wish`, `kindness` all passed).
  - **Part 3:** Live dev stack E2E (`WARMWISH_E2E_LIVE=1`) cannot be executed from this local machine without the `warmwish` AWS CLI profile; Part 3's `smoke_test.py` and `run_security_suite.py` (128 assertions) already verified the deployed dev stack.
  - **Part 4:** Fixed a test-setup bug in `test_simultaneous_withdrawals_in_revealing_preserve_both_rescue_tasks` (`backend/tests/draw/test_race_conditions.py`) where random draw pair selection could occasionally pick two leavers with a directed edge between them (`u2 -> u4`), leaving only 1 active orphaned recipient; replaced with deterministic selection of two non-organizer members with no edge between them.

### Verification evidence (2026-12-19, M4 P4-11–P4-12)

From `backend`:

```text
.venv/bin/python -m pytest tests/e2e -v --tb=short
6 passed in 1.36s

.venv/bin/python -m pytest tests/matching tests/draw -q
61 passed in 4.50s

.venv/bin/python -m pytest -q
187 passed in 14.79s
```

### Hand-off for Part 3 README ("matching engine" & "testing" sections)

- **Matching engine:** Pure-Python Kuhn's augmenting-path bipartite matcher (`backend/services/matching.py`) using `secrets.SystemRandom` for cryptographic randomization, supporting directed exclusions and rejecting impossible configurations (`NoValidMatching`). Every draw runs an independent validator (`validate_matching`) and commits all assignments + group status transition (`OPEN → DRAWN`) in a single DynamoDB `TransactWriteItems` transaction (≤ 41 actions), guaranteeing zero partial draws and zero assignment-list endpoints.
- **Testing numbers (verified 2026-12-19):** **187 backend tests passing** (`pytest -q`), including **15 matching unit/property tests** (250 randomized instances checked against a brute-force oracle for `n ≤ 6` plus 40-participant scale test), **46 draw/reveal/withdraw/lifecycle/race/privacy tests** (moto DynamoDB), and **6 end-to-end lifecycle scenarios** (`tests/e2e`).
