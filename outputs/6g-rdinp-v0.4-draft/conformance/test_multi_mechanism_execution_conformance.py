import sys
import unittest
from pathlib import Path


ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"reference"))
from multi_mechanism_network import calculate_execution_bound,simulate_mechanism_execution  # noqa: E402


class MultiMechanismExecutionConformanceTests(unittest.TestCase):
    def setUp(self):
        self.profile={"selectedMode":"BLOCK_FEC","proofWireBytes":3511,"fragmentPayloadBytes":512,"maxProofBlockErasures":2,"retryIntervalMs":32,"successfulBaseRoundTripMs":5,"clockErrorMs":1,"linkRateBytesPerMs":128,"fecEncodeMsPerParity":1,"fecDecodeMsPerErasure":2,"controlAckLossBound":2,"controlRetryIntervalMs":4,"deadlineMs":1000}
        self.profile["deadlineMs"]=calculate_execution_bound(self.profile)["correctedExecutionBoundMs"]

    def test_feedback_recovery_is_additive(self):
        bound=calculate_execution_bound(self.profile)
        self.assertEqual(8,bound["feedbackRecoveryBoundMs"]);self.assertEqual(bound["baseMechanismBoundMs"]+8,bound["correctedExecutionBoundMs"])

    def test_max_feedback_loss_completes_on_closed_bound(self):
        trace=simulate_mechanism_execution(self.profile,"feedback_loss_max")
        self.assertEqual("LEARNED",trace["status"]);self.assertEqual(trace["deadlineMs"],trace["terminalAtMs"]);self.assertEqual(1,trace["learnWrites"])

    def test_breach_and_decode_failure_never_learn(self):
        for pattern in ("e_plus_one","fec_decode_failure"):
            trace=simulate_mechanism_execution(self.profile,pattern)
            self.assertNotEqual("LEARNED",trace["status"]);self.assertEqual(0,trace["learnWrites"]);self.assertEqual("NO_DECISION_INFERRED",trace["decisionSemantics"])
