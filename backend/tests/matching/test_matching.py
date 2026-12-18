"""Unit and property tests for pure-Python Secret Santa matching (P4-02)."""

from __future__ import annotations

import ast
import itertools
import random
from pathlib import Path

import pytest

from services.matching import (
    InvalidMatchingInput,
    NoValidMatching,
    compute_matching,
    validate_matching,
)


def _brute_force_has_matching(
    participants: list[str],
    exclusions: dict[str, set[str]],
) -> bool:
    """Return True iff at least one valid perfect matching exists by exhaustive search."""
    for perm in itertools.permutations(participants):
        if all(
            recipient != giver and recipient not in exclusions.get(giver, set())
            for giver, recipient in zip(participants, perm)
        ):
            return True
    return False


def test_two_person_valid_matching():
    participants = ["u1", "u2"]
    result = compute_matching(participants, {})
    assert result == {"u1": "u2", "u2": "u1"}
    checks = validate_matching(participants, {}, result)
    assert checks["allPassed"] is True


def test_normal_group_of_five():
    participants = ["a", "b", "c", "d", "e"]
    exclusions = {"a": ["b"], "c": ["d", "e"]}
    result = compute_matching(participants, exclusions, rng=random.Random(42))
    checks = validate_matching(participants, exclusions, result)
    assert checks == {
        "noSelfAssignments": True,
        "exclusionsRespected": True,
        "everyGiverHasOneRecipient": True,
        "everyRecipientAppearsOnce": True,
        "allPassed": True,
    }


def test_large_group_of_40_completes_and_validates():
    participants = [f"user-{i:02d}" for i in range(40)]
    exclusions = {
        participants[i]: [participants[(i + 1) % 40], participants[(i + 2) % 40]]
        for i in range(40)
    }
    result = compute_matching(participants, exclusions, rng=random.Random(123))
    checks = validate_matching(participants, exclusions, result)
    assert len(result) == 40
    assert checks["allPassed"] is True


def test_everyone_excludes_one_person_raises_no_valid_matching():
    participants = ["a", "b", "c", "d"]
    exclusions = {"a": ["d"], "b": ["d"], "c": ["d"]}
    with pytest.raises(NoValidMatching):
        compute_matching(participants, exclusions)


def test_everyone_excludes_everyone_raises_no_valid_matching():
    participants = ["a", "b", "c", "d"]
    exclusions = {p: [q for q in participants if q != p] for p in participants}
    with pytest.raises(NoValidMatching):
        compute_matching(participants, exclusions)


def test_directed_exclusions_allow_reverse_and_reach_both_outcomes():
    participants = ["a", "b", "c", "d"]
    exclusions = {"a": ["b"]}
    seen_b_to_a = False
    seen_b_to_other = False
    for seed in range(50):
        result = compute_matching(participants, exclusions, rng=random.Random(seed))
        assert result["a"] != "b"
        assert validate_matching(participants, exclusions, result)["allPassed"] is True
        if result["b"] == "a":
            seen_b_to_a = True
        else:
            seen_b_to_other = True
    assert seen_b_to_a is True
    assert seen_b_to_other is True


@pytest.mark.parametrize(
    "participants",
    [
        [],
        ["only-one"],
        ["a", "a"],
        ["a", "b", "a"],
    ],
)
def test_invalid_participants_raise_invalid_matching_input(participants):
    with pytest.raises(InvalidMatchingInput):
        compute_matching(participants, {})


def test_empty_missing_and_unknown_exclusions():
    participants = ["a", "b", "c", "d"]
    exclusions = {"a": ["unknown-1", "unknown-2"]}
    result = compute_matching(participants, exclusions, rng=random.Random(7))
    checks = validate_matching(participants, exclusions, result)
    assert checks["allPassed"] is True


def test_halls_condition_violated_despite_nonempty_candidates():
    # A can only give to C, B can only give to C -> |N({A, B})| = 1 < 2.
    participants = ["a", "b", "c"]
    exclusions = {"a": ["b"], "b": ["a"]}
    with pytest.raises(NoValidMatching):
        compute_matching(participants, exclusions)


def test_randomized_property_250_instances_with_bruteforce_oracle():
    rng = random.Random(2026)
    for trial in range(250):
        n = rng.randint(2, 6) if trial < 220 else rng.randint(7, 15)
        participants = [f"p{i}" for i in range(n)]
        density = rng.uniform(0.0, 0.7)
        exclusions: dict[str, set[str]] = {}
        for giver in participants:
            banned = {
                recipient
                for recipient in participants
                if recipient != giver and rng.random() < density
            }
            if banned:
                exclusions[giver] = banned

        if n <= 6:
            possible = _brute_force_has_matching(participants, exclusions)
            if possible:
                result = compute_matching(
                    participants, exclusions, rng=random.Random(trial)
                )
                checks = validate_matching(participants, exclusions, result)
                assert checks["allPassed"] is True
            else:
                with pytest.raises(NoValidMatching):
                    compute_matching(
                        participants, exclusions, rng=random.Random(trial)
                    )
        else:
            try:
                result = compute_matching(
                    participants, exclusions, rng=random.Random(trial)
                )
            except NoValidMatching:
                continue
            checks = validate_matching(participants, exclusions, result)
            assert checks["allPassed"] is True


def test_validate_matching_rejects_handcrafted_bad_assignments():
    participants = ["a", "b", "c"]
    exclusions = {"a": ["b"]}

    # Self assignment
    self_bad = {"a": "a", "b": "c", "c": "b"}
    res_self = validate_matching(participants, exclusions, self_bad)
    assert res_self["noSelfAssignments"] is False
    assert res_self["allPassed"] is False

    # Excluded pair
    excl_bad = {"a": "b", "b": "c", "c": "a"}
    res_excl = validate_matching(participants, exclusions, excl_bad)
    assert res_excl["exclusionsRespected"] is False
    assert res_excl["allPassed"] is False

    # Duplicate recipient
    dup_bad = {"a": "c", "b": "c", "c": "a"}
    res_dup = validate_matching(participants, exclusions, dup_bad)
    assert res_dup["everyRecipientAppearsOnce"] is False
    assert res_dup["allPassed"] is False

    # Missing giver
    missing_bad = {"a": "c", "b": "a"}
    res_missing = validate_matching(participants, exclusions, missing_bad)
    assert res_missing["everyGiverHasOneRecipient"] is False
    assert res_missing["allPassed"] is False

    # Foreign recipient
    foreign_bad = {"a": "c", "b": "a", "c": "stranger"}
    res_foreign = validate_matching(participants, exclusions, foreign_bad)
    assert res_foreign["everyGiverHasOneRecipient"] is False
    assert res_foreign["everyRecipientAppearsOnce"] is False
    assert res_foreign["allPassed"] is False


def test_injected_rng_is_reproducible_and_module_is_pure():
    participants = [f"u{i}" for i in range(10)]
    exclusions = {"u0": ["u1"], "u2": ["u3"]}
    first = compute_matching(participants, exclusions, rng=random.Random(999))
    second = compute_matching(participants, exclusions, rng=random.Random(999))
    assert first == second

    # Default rng (secrets.SystemRandom) works without passing rng
    default_res = compute_matching(participants, exclusions)
    assert validate_matching(participants, exclusions, default_res)["allPassed"] is True

    # Pure Python check: no boto3/botocore imports in services/matching.py
    matching_src = (
        Path(__file__).resolve().parents[2] / "services" / "matching.py"
    ).read_text(encoding="utf-8")
    tree = ast.parse(matching_src)
    imported = {
        node.names[0].name.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
    } | {
        (node.module or "").split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
    }
    assert "boto3" not in imported
    assert "botocore" not in imported
