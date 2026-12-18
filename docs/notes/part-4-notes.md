# Part 4 notes

## AI tools used

- Antigravity (Gemini 4 Hydrogen) — P4-01 (`backend/services/matching.py`) and P4-02 (`backend/tests/matching/test_matching.py`).

## Milestone

M0 (`P4-01` and `P4-02`) on branch `part4-01-02`.

## What was built

| Task | Files | Notes |
|---|---|---|
| P4-01 | `backend/services/matching.py` | Pure-Python Kuhn augmenting-path matcher (`compute_matching`), independent validator (`validate_matching`), `MatchingError`, `InvalidMatchingInput`, `NoValidMatching`. Uses `secrets.SystemRandom` by default and accepts an injected `rng`. |
| P4-02 | `backend/tests/matching/test_matching.py` | 15 test cases covering 2-person, 5-person, 40-person, everyone-excludes-one, everyone-excludes-everyone, directed exclusions, invalid inputs (`<2` or duplicates), empty/unknown exclusions, Hall's condition violation, 250-trial randomized property test with brute-force oracle for `n <= 6`, bad-assignment validation checks, RNG reproducibility, and pure-Python AST check (no `boto3`/`botocore`). |

## How to test

From the repo root:

```bash
cd backend
.venv/bin/python -m pytest tests/matching -v --tb=short
```

## Evidence

Command (2026-12-18):

```text
cd backend && .venv/bin/python -m pytest tests/matching -v --tb=short
```

```text
============================= test session starts ==============================
platform darwin -- Python 3.14.7, pytest-9.2.0, pluggy-1.7.0 -- /Users/abhaykumar/Warm Wish/WarmWish/backend/.venv/bin/python
cachedir: .pytest_cache
rootdir: /Users/abhaykumar/Warm Wish/WarmWish/backend
configfile: pytest.ini
collecting ... 
collected 15 items                                                             

tests/matching/test_matching.py::test_two_person_valid_matching PASSED   [  6%]
tests/matching/test_matching.py::test_normal_group_of_five PASSED        [ 13%]
tests/matching/test_matching.py::test_large_group_of_40_completes_and_validates PASSED [ 20%]
tests/matching/test_matching.py::test_everyone_excludes_one_person_raises_no_valid_matching PASSED [ 26%]
tests/matching/test_matching.py::test_everyone_excludes_everyone_raises_no_valid_matching PASSED [ 33%]
tests/matching/test_matching.py::test_directed_exclusions_allow_reverse_and_reach_both_outcomes PASSED [ 40%]
tests/matching/test_matching.py::test_invalid_participants_raise_invalid_matching_input[participants0] PASSED [ 46%]
tests/matching/test_matching.py::test_invalid_participants_raise_invalid_matching_input[participants1] PASSED [ 53%]
tests/matching/test_matching.py::test_invalid_participants_raise_invalid_matching_input[participants2] PASSED [ 60%]
tests/matching/test_matching.py::test_invalid_participants_raise_invalid_matching_input[participants3] PASSED [ 66%]
tests/matching/test_matching.py::test_empty_missing_and_unknown_exclusions PASSED [ 73%]
tests/matching/test_matching.py::test_halls_condition_violated_despite_nonempty_candidates PASSED [ 80%]
tests/matching/test_matching.py::test_randomized_property_250_instances_with_bruteforce_oracle PASSED [ 86%]
tests/matching/test_matching.py::test_validate_matching_rejects_handcrafted_bad_assignments PASSED [ 93%]
tests/matching/test_matching.py::test_injected_rng_is_reproducible_and_module_is_pure PASSED [100%]

============================== 15 passed in 0.03s ==============================
```

## What others need

- `compute_matching` and `validate_matching` match the frozen signatures in `docs/INTERFACES.md` §11.
- P4-03 onward (`assignments_store.py`, `draw_service.py`, handlers) are not implemented yet and will start in M1 once Part 2's M0 helpers are on `main`.
