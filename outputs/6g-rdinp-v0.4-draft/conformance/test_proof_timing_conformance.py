import copy
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "reference"))
from proof_timing import (  # noqa: E402
    ProofTimingError, admit_proof_timing, calculate_proof_timing,
    check_runtime_loss_assumption,
)


class ProofTimingConformanceTests(unittest.TestCase):
    def setUp(self):
        self.contract = {
            "fragmentTransportMode": "SEQUENTIAL-STOP-AND-WAIT-ARQ",
            "proofWireBytes": 909, "fragmentPayloadBytes": 512, "proofFragments": 2,
            "boundedConsecutiveFragmentLoss": 2, "fragmentRetryIntervalMs": 8,
            "maxSuccessfulFragmentRoundTripMs": 5, "clockErrorMs": 1,
            "certifiedEncodeMs": 2, "maxReassemblyMs": 3,
            "certifiedVerifyMs": 2, "certifiedPersistMs": 3,
            "otherRecoveryPhasesBoundMs": 50, "remainingDeadlineMs": 0,
        }

    def test_deadline_equality_accepts_and_minus_one_rejects(self):
        bound = calculate_proof_timing(self.contract)["totalRecoveryBoundMs"]
        equal = {**self.contract, "remainingDeadlineMs": bound}
        below = {**self.contract, "remainingDeadlineMs": bound - 1}
        self.assertTrue(admit_proof_timing(equal)["admitted"])
        rejected = admit_proof_timing(below)
        self.assertFalse(rejected["admitted"])
        self.assertEqual("DEADLINE_BUDGET_INSUFFICIENT", rejected["errorCode"])

    def test_fragment_count_mismatch_fails_closed(self):
        changed = copy.deepcopy(self.contract); changed["proofFragments"] = 3
        with self.assertRaises(ProofTimingError) as raised:
            calculate_proof_timing(changed)
        self.assertEqual("PROOF_TIMING_PROFILE_INVALID", raised.exception.code)

    def test_b_plus_one_is_assumption_bound_exceeded(self):
        with self.assertRaises(ProofTimingError) as raised:
            check_runtime_loss_assumption(3, self.contract)
        self.assertEqual("ASSUMPTION_BOUND_EXCEEDED", raised.exception.code)
