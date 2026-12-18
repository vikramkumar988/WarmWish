"""Pure-Python Secret Santa bipartite matching and independent validation (D-21, D-22)."""

from __future__ import annotations

import random
import secrets
from collections.abc import Collection, Mapping, Sequence


class MatchingError(Exception):
    """Base error for Secret Santa matching failures."""


class InvalidMatchingInput(MatchingError, ValueError):
    """Raised when participants are fewer than 2 or contain duplicates."""


class NoValidMatching(MatchingError):
    """Raised when no perfect matching exists given the exclusions."""


def compute_matching(
    participants: Sequence[str],
    exclusions: Mapping[str, Collection[str]],
    rng: random.Random | None = None,
) -> dict[str, str]:
    """Compute a perfect directed Secret Santa matching using Kuhn's augmenting paths.

    Each participant is assigned exactly one distinct recipient, with no self-assignments
    and respecting directed ``exclusions`` (``giver -> recipients they must not give to``).
    Exclusion IDs not present in ``participants`` are ignored.

    Note:
        Augmenting-path selection with shuffled giver and candidate orders produces a
        randomized valid matching, but is not guaranteed to be uniform over all
        possible perfect matchings (acceptable for MVP).
    """
    rng = rng or secrets.SystemRandom()
    ids = list(participants)
    if len(ids) < 2 or len(set(ids)) != len(ids):
        raise InvalidMatchingInput("need >= 2 unique participants")

    exclusions_map = exclusions or {}
    allowed: dict[str, list[str]] = {}
    for giver in ids:
        banned = set(exclusions_map.get(giver, ())) | {giver}
        cands = [recipient for recipient in ids if recipient not in banned]
        rng.shuffle(cands)
        allowed[giver] = cands

    givers = ids[:]
    rng.shuffle(givers)
    giver_of: dict[str, str] = {}

    def try_assign(giver: str, seen: set[str]) -> bool:
        for recipient in allowed[giver]:
            if recipient in seen:
                continue
            seen.add(recipient)
            if recipient not in giver_of or try_assign(giver_of[recipient], seen):
                giver_of[recipient] = giver
                return True
        return False

    for giver in givers:
        if not try_assign(giver, set()):
            raise NoValidMatching("no perfect matching exists")

    return {giver: recipient for recipient, giver in giver_of.items()}


def validate_matching(
    participants: Sequence[str],
    exclusions: Mapping[str, Collection[str]],
    assignment: Mapping[str, str],
) -> dict[str, bool]:
    """Independently verify a Secret Santa assignment against all matching invariants.

    Never reuses ``compute_matching`` internals. Returns a dict with boolean checks:
    ``noSelfAssignments``, ``exclusionsRespected``, ``everyGiverHasOneRecipient``,
    ``everyRecipientAppearsOnce``, and ``allPassed``.
    """
    ids = list(participants)
    participant_set = set(ids)
    if len(ids) < 2 or len(participant_set) != len(ids):
        raise InvalidMatchingInput("need >= 2 unique participants")

    exclusions_map = exclusions or {}
    assignment_dict = dict(assignment)

    every_giver_has_one_recipient = (
        len(assignment_dict) == len(ids)
        and set(assignment_dict.keys()) == participant_set
        and all(recipient in participant_set for recipient in assignment_dict.values())
    )
    every_recipient_appears_once = (
        len(assignment_dict) == len(ids)
        and set(assignment_dict.values()) == participant_set
    )
    no_self_assignments = all(
        giver != recipient for giver, recipient in assignment_dict.items()
    )
    exclusions_respected = all(
        recipient not in set(exclusions_map.get(giver, ()))
        for giver, recipient in assignment_dict.items()
    )
    all_passed = (
        no_self_assignments
        and exclusions_respected
        and every_giver_has_one_recipient
        and every_recipient_appears_once
    )

    return {
        "noSelfAssignments": no_self_assignments,
        "exclusionsRespected": exclusions_respected,
        "everyGiverHasOneRecipient": every_giver_has_one_recipient,
        "everyRecipientAppearsOnce": every_recipient_appears_once,
        "allPassed": all_passed,
    }
