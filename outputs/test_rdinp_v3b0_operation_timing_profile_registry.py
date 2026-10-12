#!/usr/bin/env python3
"""Tests for exact per-operation timing profile coverage and blocking gates."""
import json
import unittest
from pathlib import Path

from build_rdinp_v3b0_operation_timing_profile_registry import (
    ATTEMPT_MAP, INTERFACE, INVENTORY, PREREG, SCHEMA, build_registry,
)


HERE = Path(__file__).resolve().parent


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def registry_fixture():
    return build_registry(load_json(INVENTORY), PREREG.read_text(encoding="utf-8"),
                          INTERFACE.read_text(encoding="utf-8"), load_json(ATTEMPT_MAP),
                          load_json(SCHEMA))


class OperationTimingProfileRegistryTests(unittest.TestCase):
    def test_registry_covers_exact_inventory_once(self):
        registry = registry_fixture()
        inventory = load_json(INVENTORY)
        self.assertEqual(len(registry["operationFamilies"]), 12)
        self.assertEqual(
            [row["operationClassId"] for row in registry["operationFamilies"]],
            [row["operationClassId"] for row in inventory["operationFamilies"]],
        )
        self.assertEqual(len(set(row["operationClassId"] for row in registry["operationFamilies"])), 12)

    def test_every_message_pair_and_initiator_matches_inventory(self):
        registry = registry_fixture()
        inventory = load_json(INVENTORY)
        for candidate, source in zip(registry["operationFamilies"], inventory["operationFamilies"]):
            self.assertEqual(candidate["initiator"], source["initiator"])
            self.assertEqual(candidate["requestType"], source["requestType"])
            self.assertEqual(candidate["responseType"], source["responseType"])

    def test_rto_family_coverage_is_ten_ordinary_and_two_freshness(self):
        summary = registry_fixture()["coverageSummary"]
        self.assertEqual(summary["ordinaryCandidateFamilyCount"], 10)
        self.assertEqual(summary["freshnessCriticalCandidateFamilyCount"], 2)
        self.assertEqual(summary["familiesWithoutExplicitRtoRow"], 0)

    def test_matrix_finish_now_has_explicit_ordinary_profile_row(self):
        rows = {row["operationClassId"]: row for row in registry_fixture()["operationFamilies"]}
        matrix_finish = rows["matrix_finish"]
        self.assertEqual(matrix_finish["rtoProfileId"], "ORDINARY_250MS_CANDIDATE")
        self.assertEqual(matrix_finish["rtoNsCandidate"], "250000000")
        self.assertEqual(matrix_finish["operationDeadlineCapNsCandidate"], "2250000000")

    def test_deadline_caps_recompute_from_nine_candidate_attempts(self):
        for row in registry_fixture()["operationFamilies"]:
            self.assertEqual(int(row["operationDeadlineCapNsCandidate"]),
                             row["maxAttemptsCandidate"] * int(row["rtoNsCandidate"]))

    def test_no_unknown_bound_is_defaulted_to_zero_and_all_a9_gates_block(self):
        registry = registry_fixture()
        self.assertEqual(registry["coverageSummary"]["familiesWithoutDOrRBounds"], 12)
        for row in registry["operationFamilies"]:
            self.assertIsNone(row["maxRetryDispatchLagNs"])
            self.assertIsNone(row["maxSemanticResponseLatencyNs"])
            self.assertIsNone(row["maxSemanticToTerminalLatchLatencyNs"])
            self.assertEqual(row["protocolCompletionEndpoint"], "UNRESOLVED_D11")
            self.assertEqual(row["strictA9ProtocolCompletionGate"], "BLOCKED_D11_AND_UNPROVEN_D_R")

    def test_schema_forbids_qualification_promotion(self):
        registry = registry_fixture()
        self.assertFalse(registry["candidateDecisionApproved"])
        self.assertFalse(registry["qualificationEligible"])
        self.assertFalse(registry["formalHostRunAllowed"])
        registry["qualificationEligible"] = True
        from jsonschema import Draft202012Validator
        errors = list(Draft202012Validator(load_json(SCHEMA)).iter_errors(registry))
        self.assertTrue(errors)

    def test_builder_fails_closed_if_matrix_finish_profile_row_is_removed(self):
        with self.assertRaises(ValueError):
            build_registry(load_json(INVENTORY),
                           PREREG.read_text(encoding="utf-8").replace("MATRIX_FINISH", "MATRIX_COMPLETION"),
                           INTERFACE.read_text(encoding="utf-8"), load_json(ATTEMPT_MAP), load_json(SCHEMA))

    def test_builder_fails_closed_if_attempt_map_loses_a_wire_message(self):
        attempt_map = load_json(ATTEMPT_MAP)
        attempt_map["messages"] = attempt_map["messages"][:-1]
        with self.assertRaises(ValueError):
            build_registry(load_json(INVENTORY), PREREG.read_text(encoding="utf-8"),
                           INTERFACE.read_text(encoding="utf-8"), attempt_map, load_json(SCHEMA))

    def test_builder_fails_closed_if_attempt_map_schema_pin_is_stale(self):
        attempt_map = load_json(ATTEMPT_MAP)
        schema_name = next(iter(attempt_map["sourceSchemaSha256"]))
        attempt_map["sourceSchemaSha256"][schema_name] = "0" * 64
        with self.assertRaises(ValueError):
            build_registry(load_json(INVENTORY), PREREG.read_text(encoding="utf-8"),
                           INTERFACE.read_text(encoding="utf-8"), attempt_map, load_json(SCHEMA))


if __name__ == "__main__":
    unittest.main(verbosity=2)
