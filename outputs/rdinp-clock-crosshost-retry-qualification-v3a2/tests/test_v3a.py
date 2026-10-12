#!/usr/bin/env python3
from __future__ import print_function

import itertools
import collections
import json
import pathlib
import sys
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "common"))

from hash_ledger import HashLedger, read_and_verify
from plan import (expected_probe_key_multisets, expected_probe_key_sets,
                  load_plan, plan_digest, validate_plan)


def respects_burst_bound(pattern, burst_bound):
    run = 0
    for delivered in pattern:
        if delivered:
            run = 0
        else:
            run += 1
            if run > burst_bound:
                return False
    return True


class RetryProofTests(unittest.TestCase):
    def test_exhaustive_sufficiency_through_b2(self):
        for burst_bound in range(3):
            attempts = (burst_bound + 1) ** 2
            for requests in itertools.product((False, True), repeat=attempts):
                if not respects_burst_bound(requests, burst_bound):
                    continue
                delivered_request_count = sum(1 for value in requests if value)
                self.assertGreaterEqual(delivered_request_count, burst_bound + 1)
                for responses in itertools.product((False, True),
                                                   repeat=delivered_request_count):
                    if respects_burst_bound(responses, burst_bound):
                        self.assertTrue(any(responses))

    def test_eight_attempt_counterexample_for_b2(self):
        requests = (False, False, True, False, False, True, False, False)
        responses = (False, False)
        self.assertTrue(respects_burst_bound(requests, 2))
        self.assertTrue(respects_burst_bound(responses, 2))
        self.assertEqual(sum(1 for value in requests if value), 2)
        self.assertFalse(any(responses))


class FrozenPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = load_plan(ROOT / "qualification-plan.json")

    def test_plan_is_valid_and_exactly_24_trials(self):
        self.assertEqual(validate_plan(self.plan), [])
        self.assertEqual(len(self.plan["trials"]), 24)
        self.assertEqual(self.plan["trialCount"], 24)

    def test_each_scenario_has_exactly_three_repetitions(self):
        counts = {}
        for trial in self.plan["trials"]:
            counts[trial["scenario"]] = counts.get(trial["scenario"], 0) + 1
        self.assertEqual(set(counts.values()), {3})
        self.assertEqual(len(counts), 8)

    def test_v3a2_eligibility_policy_is_frozen(self):
        self.assertEqual(self.plan["version"], "retry-qualification-v3a2")
        self.assertEqual(self.plan["maximumFreshRunAttempts"], 3)
        self.assertEqual(
            self.plan["runSelectionRule"],
            "FIRST_FULL_RUN_PASSING_ALL_ELIGIBILITY_AND_INSTRUMENT_FIDELITY_GATES")
        self.assertEqual(
            self.plan["identityComparison"],
            "MULTISET_PLUS_ADJACENT_PAYLOAD_SHA256")
        self.assertTrue(self.plan["instrumentFidelityRequired"])
        self.assertEqual(self.plan["explicitAbortMessage"], "QUAL_MATRIX_ABORT")
        self.assertTrue(all(item["trialId"].startswith("V3A2-")
                            for item in self.plan["trials"]))

    def test_worst_legal_trace_requires_attempt_nine(self):
        rows = [item for item in self.plan["trials"]
                if item["scenario"] == "B2_COMPOSED_WORST"]
        self.assertEqual(len(rows), 3)
        for row in rows:
            self.assertEqual(row["requestDropAttempts"], [1, 2, 4, 5, 7, 8])
            self.assertEqual(row["responseDropAttempts"], [3, 6])
            self.assertEqual(row["expectedSuccessfulAttempt"], 9)
            self.assertEqual(row["expectedClientProbeSends"], 33)
            request_pattern = [attempt not in row["requestDropAttempts"]
                               for attempt in range(1, 10)]
            response_pattern = [attempt not in row["responseDropAttempts"]
                                for attempt in (3, 6, 9)]
            self.assertTrue(respects_burst_bound(request_pattern, 2))
            self.assertTrue(respects_burst_bound(response_pattern, 2))

    def test_fail_closed_trials_stop_after_sequence_twelve(self):
        rows = [item for item in self.plan["trials"]
                if item["expectedTerminal"] == "ASSUMPTION_BOUND_EXCEEDED"]
        self.assertEqual(len(rows), 6)
        for row in rows:
            self.assertIsNone(row["expectedSuccessfulAttempt"])
            self.assertEqual(row["expectedCompletedSequences"], 12)
            self.assertEqual(row["expectedClientProbeSends"], 21)

    def test_fault_isolated_to_sequence_thirteen(self):
        for row in self.plan["trials"]:
            self.assertEqual(row["sampleTarget"], 25)
            self.assertEqual(row["targetSequence"], 13)

    def test_rehashed_top_level_mutation_is_rejected(self):
        changed = json.loads(json.dumps(self.plan))
        changed["burstBound"] = 3
        changed["planSha256"] = plan_digest(changed)
        self.assertTrue(validate_plan(changed))

    def test_rehashed_trial_semantic_mutation_is_rejected(self):
        changed = json.loads(json.dumps(self.plan))
        changed["trials"][0]["expectedSuccessfulAttempt"] = 9
        changed["planSha256"] = plan_digest(changed)
        self.assertTrue(validate_plan(changed))

    def test_exact_identity_sets_include_run_sequence_and_attempt(self):
        trial = self.plan["trials"][0]
        probe_id = "run-x:%s" % trial["trialId"]
        layers = expected_probe_key_sets(trial, "run-x", probe_id)
        expected = set(("run-x", trial["trialId"], probe_id, sequence, 1)
                       for sequence in range(1, 26))
        self.assertEqual(layers["clientSend"], expected)
        self.assertEqual(layers["clientResponse"], expected)

    def test_multiset_gate_rejects_a_duplicate_hidden_by_set_projection(self):
        trial = self.plan["trials"][0]
        probe_id = "run-x:%s" % trial["trialId"]
        expected = expected_probe_key_multisets(trial, "run-x", probe_id)
        observed = collections.Counter(expected["clientSend"])
        duplicated = next(iter(observed))
        observed[duplicated] += 1
        self.assertEqual(set(observed), set(expected["clientSend"]))
        self.assertNotEqual(observed, expected["clientSend"])


class EvidenceTests(unittest.TestCase):
    def test_hash_ledger_round_trip_and_tamper_detection(self):
        with tempfile.TemporaryDirectory(prefix="rdinp-v3a-ledger-") as temporary:
            path = pathlib.Path(temporary) / "events.jsonl"
            ledger = HashLedger(path)
            ledger.append({"event": "A", "value": 1})
            ledger.append({"event": "B", "value": 2})
            head = ledger.chain_head
            ledger.close()
            records, errors, observed_head = read_and_verify(path)
            self.assertEqual(len(records), 2)
            self.assertEqual(errors, [])
            self.assertEqual(observed_head, head)
            text = path.read_text(encoding="utf-8")
            path.write_text(text.replace('"value":1', '"value":9'), encoding="utf-8")
            _, tamper_errors, _ = read_and_verify(path)
            self.assertTrue(any(item.startswith("record-hash:") for item in tamper_errors))

    def test_runtime_uses_local_monotonic_deadlines(self):
        client = (ROOT / "common" / "qualification_client.py").read_text(encoding="utf-8")
        self.assertIn("matrix_deadline = time.monotonic()", client)
        self.assertIn("trial_deadline = min(matrix_deadline", client)
        self.assertIn("remaining_seconds", client)

    def test_wrappers_refuse_existing_data_and_propagate_status(self):
        windows = (ROOT / "windows" / "Run-ClientMatrixOnce.ps1").read_text(encoding="utf-8")
        linux = (ROOT / "linux" / "run-host-matrix-once.sh").read_text(encoding="utf-8")
        self.assertIn("data already exists; refusing", windows)
        self.assertIn("exit $finalExit", windows)
        self.assertIn("test ! -e data", linux)
        self.assertIn("SERVER_EXIT", linux)
        self.assertIn("RELAY_EXIT", linux)
        self.assertIn("verify_manifest.py", windows)
        self.assertIn("verify_manifest.py", linux)
        self.assertIn("packageManifestSha256", windows)
        self.assertIn("packageManifestSha256", linux)
        self.assertIn("AttemptOrdinal", windows)
        self.assertIn("attemptOrdinal", windows)
        self.assertIn("ATTEMPT_ORDINAL", linux)
        self.assertIn("attemptOrdinal", linux)

    def test_plan_json_is_closed_by_semantic_validator(self):
        document = json.loads((ROOT / "qualification-plan.json").read_text(encoding="utf-8"))
        self.assertEqual(validate_plan(document), [])

    def test_preregistered_attempt_selection_and_failure_archiving_are_explicit(self):
        preregistration = (ROOT / "PREREGISTRATION.md").read_text(encoding="utf-8")
        runbook = (ROOT / "RUNBOOK.md").read_text(encoding="utf-8")
        self.assertIn("At most three fresh V3-A2 full-run attempts", preregistration)
        self.assertIn("first attempt passing every", preregistration)
        self.assertIn("Package-ClientEvidenceOnce.ps1", runbook)
        self.assertIn("This failed attempt counts against the maximum of three", runbook)


if __name__ == "__main__":
    unittest.main(verbosity=2)
