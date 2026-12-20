"""Offline checks for the P3-10 live security-suite manifest and assertions."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from security.run_security_suite import (
    SecurityFailure,
    _contains_private_key,
    _expect_reveal_shape,
    load_route_table,
    route_probes,
)


class P3SecuritySuiteTests(unittest.TestCase):
    def test_manifest_covers_every_declared_route_without_assignment_listing(self) -> None:
        routes = load_route_table()
        probes = route_probes("group-probe")

        self.assertEqual(len(routes), 25)
        self.assertEqual({probe.key for probe in probes}, set(routes))
        self.assertEqual(sum(probe.group_scoped for probe in probes), 23)
        self.assertFalse(any("assignment" in probe.key.lower() for probe in probes))

    def test_private_field_detector_checks_nested_responses(self) -> None:
        self.assertTrue(_contains_private_key({"data": [{"giverSub": "private"}]}))
        self.assertTrue(_contains_private_key({"data": {"assignmentList": []}}))
        self.assertFalse(_contains_private_key({"data": {"recipient": {"displayName": "A"}}}))
        self.assertFalse(
            _contains_private_key(
                {"checks": {"noSelfAssignments": True, "noPartialAssignments": True}}
            )
        )

    def test_reveal_shape_rejects_assignment_lists_and_accepts_one_recipient(self) -> None:
        _expect_reveal_shape({"recipient": {"displayName": "A"}, "drawVersion": 1})
        with self.assertRaises(SecurityFailure):
            _expect_reveal_shape({"recipient": {"displayName": "A"}, "assignments": []})

if __name__ == "__main__":
    unittest.main()
