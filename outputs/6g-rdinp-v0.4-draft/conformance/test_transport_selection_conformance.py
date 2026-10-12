import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "reference"))
from transport_mechanisms import evaluate_transport_mechanisms, select_transport_mechanism  # noqa: E402


class TransportSelectionConformanceTests(unittest.TestCase):
    def setUp(self):
        self.request = {
            "proofWireBytes": 3511, "fragmentPayloadBytes": 512,
            "maxProofBlockErasures": 2, "retryIntervalMs": 32,
            "successfulBaseRoundTripMs": 5, "clockErrorMs": 1,
            "linkRateBytesPerMs": 128, "fecEncodeMsPerParity": 1,
            "fecDecodeMsPerErasure": 2, "deadlineMs": 100,
        }

    def test_selection_is_deadline_feasible_and_pareto(self):
        result = select_transport_mechanism(self.request)
        selected = next(item for item in result["alternatives"] if item["mode"] == result["selectedMode"])
        self.assertEqual("SELECTED", result["status"])
        self.assertTrue(selected["deadlineFeasible"] and selected["paretoOptimal"])

    def test_no_feasible_mode_fails_closed(self):
        result = select_transport_mechanism({**self.request, "deadlineMs": 1})
        self.assertEqual("REJECTED", result["status"])
        self.assertIsNone(result["selectedMode"])
        self.assertEqual("NO_TRANSPORT_MECHANISM_FEASIBLE", result["errorCode"])

    def test_reported_pareto_modes_have_no_strict_dominator(self):
        alternatives = evaluate_transport_mechanisms(self.request)
        for item in alternatives:
            dominated = any(other["nominalWireBytes"] <= item["nominalWireBytes"] and other["worstLatencyMs"] <= item["worstLatencyMs"] and (other["nominalWireBytes"] < item["nominalWireBytes"] or other["worstLatencyMs"] < item["worstLatencyMs"]) for other in alternatives)
            self.assertEqual(not dominated, item["paretoOptimal"])
