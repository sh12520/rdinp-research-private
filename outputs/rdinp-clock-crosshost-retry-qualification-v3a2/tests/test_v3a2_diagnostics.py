#!/usr/bin/env python3
from __future__ import print_function

import collections
import copy
import pathlib
import sys
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "common"))

from plan import expected_probe_key_multisets, load_plan
from qualification_client import rejection_run_classification, validate_finish_ack
from qualification_server import evaluate_trial_finish


class FinishEvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = load_plan(ROOT / "qualification-plan.json")
        cls.run_id = "v3a2-test-run"
        cls.trial = cls.plan["trials"][0]
        cls.probe_id = "%s:%s" % (cls.run_id, cls.trial["trialId"])

    def active(self):
        expected = expected_probe_key_multisets(
            self.trial, self.run_id, self.probe_id)["serverReceive"]
        request_hashes = {}
        response_request_hashes = {}
        response_hashes = {}
        for identity, count in expected.items():
            request_hashes[identity] = collections.Counter({"a" * 64: count})
            response_request_hashes[identity] = collections.Counter({"a" * 64: count})
            response_hashes[identity] = collections.Counter({"b" * 64: count})
        return {
            "trialId": self.trial["trialId"],
            "probeId": self.probe_id,
            "plan": self.trial,
            "requestKeyCounts": collections.Counter(expected),
            "responseKeyCounts": collections.Counter(expected),
            "requestPayloadHashes": request_hashes,
            "responseRequestPayloadHashes": response_request_hashes,
            "responsePayloadHashes": response_hashes,
            "uniqueSequences": set(range(1, 26)),
        }

    def finish(self):
        return {
            "studyRunId": self.run_id,
            "trialId": self.trial["trialId"],
            "probeId": self.probe_id,
            "terminal": self.trial["expectedTerminal"],
            "successfulTargetAttempt": self.trial["expectedSuccessfulAttempt"],
            "completedSequences": list(
                range(1, self.trial["expectedCompletedSequences"] + 1)),
        }

    def test_valid_finish_is_accepted(self):
        result = evaluate_trial_finish(self.finish(), self.active(), self.run_id)
        self.assertTrue(result["accepted"])
        self.assertEqual(result["reasonCodes"], [])
        self.assertEqual(len(result["diffDigest"]), 64)
        self.assertEqual(result["counts"]["observedServerReceives"], 25)

    def test_missing_identity_is_exact_and_deterministic(self):
        active = self.active()
        missing = sorted(active["requestKeyCounts"])[12]
        for field in ("requestKeyCounts", "responseKeyCounts"):
            del active[field][missing]
        for field in ("requestPayloadHashes", "responseRequestPayloadHashes",
                      "responsePayloadHashes"):
            del active[field][missing]
        first = evaluate_trial_finish(self.finish(), active, self.run_id)
        second = evaluate_trial_finish(self.finish(), active, self.run_id)
        self.assertFalse(first["accepted"])
        self.assertIn("SERVER_REQUEST_MULTISET_MISMATCH", first["reasonCodes"])
        self.assertIn("SERVER_RESPONSE_MULTISET_MISMATCH", first["reasonCodes"])
        self.assertEqual(first["diffDigest"], second["diffDigest"])
        self.assertEqual(
            first["fullDiff"]["serverReceive"]["missing"][0]["identity"],
            "|".join(str(item) for item in missing))

    def test_duplicate_is_not_hidden_by_set_projection(self):
        active = self.active()
        identity = sorted(active["requestKeyCounts"])[0]
        active["requestKeyCounts"][identity] += 1
        active["responseKeyCounts"][identity] += 1
        active["requestPayloadHashes"][identity]["a" * 64] += 1
        active["responseRequestPayloadHashes"][identity]["a" * 64] += 1
        active["responsePayloadHashes"][identity]["b" * 64] += 1
        result = evaluate_trial_finish(self.finish(), active, self.run_id)
        self.assertFalse(result["accepted"])
        self.assertIn("SERVER_REQUEST_DUPLICATE_IDENTITY", result["reasonCodes"])
        self.assertIn("SERVER_RESPONSE_DUPLICATE_IDENTITY", result["reasonCodes"])

    def test_payload_substitution_is_rejected(self):
        active = self.active()
        identity = sorted(active["requestKeyCounts"])[0]
        active["responseRequestPayloadHashes"][identity] = collections.Counter(
            {"c" * 64: 1})
        result = evaluate_trial_finish(self.finish(), active, self.run_id)
        self.assertFalse(result["accepted"])
        self.assertIn("REQUEST_RESPONSE_PAYLOAD_SHA_DISCONTINUITY",
                      result["reasonCodes"])


class ClientDiagnosticContractTests(unittest.TestCase):
    def test_structured_rejection_ack_is_accepted_as_diagnostic_evidence(self):
        ack = {
            "accepted": False,
            "failureClass": "INSTRUMENT_FIDELITY_INVALID",
            "reasonCodes": ["SERVER_REQUEST_MULTISET_MISMATCH"],
            "counts": {"expectedServerReceives": 26,
                       "observedServerReceives": 25},
            "diffDigest": "d" * 64,
        }
        self.assertEqual(validate_finish_ack(ack), [])
        self.assertEqual(
            rejection_run_classification(ack["reasonCodes"]),
            "INSTRUMENT_FIDELITY_INVALID_CONFIRMATORY_RUN")

    def test_malformed_or_duplicate_diagnostics_fail_closed(self):
        ack = {
            "accepted": False,
            "failureClass": "INSTRUMENT_FIDELITY_INVALID",
            "reasonCodes": ["X", "X"],
            "counts": {"observed": 1},
            "diffDigest": "not-a-digest",
        }
        errors = validate_finish_ack(ack)
        self.assertIn("duplicate-reason-codes", errors)
        self.assertIn("diff-digest", errors)


class RelayAbortStaticTests(unittest.TestCase):
    def test_abort_is_control_only_and_does_not_change_probe_drop_logic(self):
        source = (ROOT / "common" / "loss_relay.py").read_text(encoding="utf-8")
        self.assertIn('message_type == "QUAL_MATRIX_ABORT"', source)
        self.assertIn('message_type == "QUAL_MATRIX_ABORT_ACK"', source)
        self.assertIn('sequence == trial["targetSequence"]', source)
        self.assertNotIn("repair", source.lower())


if __name__ == "__main__":
    unittest.main(verbosity=2)
