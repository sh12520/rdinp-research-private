import json
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "reference"))
from fragment_network import simulate_fragment_transport  # noqa: E402
from proof_timing import calculate_proof_timing  # noqa: E402


class FragmentNetworkConformanceTests(unittest.TestCase):
    def setUp(self):
        self.contract = {
            "fragmentTransportMode": "SEQUENTIAL-STOP-AND-WAIT-ARQ",
            "proofBudgetDigest": "a" * 64,
            "proofWireBytes": 909, "fragmentPayloadBytes": 512, "proofFragments": 2,
            "boundedConsecutiveFragmentLoss": 2, "fragmentRetryIntervalMs": 8,
            "maxSuccessfulFragmentRoundTripMs": 5, "clockErrorMs": 1,
            "certifiedEncodeMs": 1, "maxReassemblyMs": 1,
            "certifiedVerifyMs": 1, "certifiedPersistMs": 1,
            "otherRecoveryPhasesBoundMs": 20, "remainingDeadlineMs": 0,
        }
        self.contract["remainingDeadlineMs"] = calculate_proof_timing(self.contract)["totalRecoveryBoundMs"]

    def test_bounded_worst_case_finishes_on_closed_deadline(self):
        trace = simulate_fragment_transport(self.contract, "data_loss_max")
        self.assertEqual("LEARNED", trace["status"])
        self.assertEqual(trace["deadlineMs"], trace["terminalAtMs"])
        self.assertEqual(1, trace["learnWrites"])

    def test_ack_loss_is_deduplicated_without_double_learn(self):
        trace = simulate_fragment_transport(self.contract, "ack_loss_max")
        self.assertGreater(trace["duplicatesIgnored"], 0)
        self.assertEqual(trace["proofFragments"], trace["uniqueFragments"])
        self.assertEqual(1, trace["learnWrites"])

    def test_b_plus_one_fails_closed_without_decision_inference(self):
        trace = simulate_fragment_transport(self.contract, "breach_bplus1")
        self.assertIn(trace["status"], {"ASSUMPTION_BOUND_EXCEEDED", "DEADLINE_EXPIRED"})
        self.assertLessEqual(trace["terminalAtMs"], trace["deadlineMs"])
        self.assertEqual(0, trace["learnWrites"])
        self.assertEqual("NO_DECISION_INFERRED", trace["decisionSemantics"])
