"""Option-C decision-aid tests; current online API remains unchanged."""

import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "expired-intent-replay-candidate-c"))
from option_c import PROBLEM, classify, map_local_error  # noqa: E402
from tests.test_resource_ledger import FakeClock, intent, ledger  # noqa: E402


class ExpiredIntentReplayOptionCTests(unittest.TestCase):
    def test_reference_ledger_expiry_maps_to_local_not_authoritative_terminal(self):
        with tempfile.TemporaryDirectory() as directory:
            clock = FakeClock()
            instance = ledger(Path(directory) / "resource.sqlite", clock)
            try:
                request = intent()
                offer = instance.handle_intent(request, "agent-a")
                self.assertEqual("RESOURCE_OFFER", offer["status"])
                clock.advance_ms(2100)
                with self.assertRaisesRegex(ValueError, "^RESERVATION_EXPIRED$") as caught:
                    instance.handle_intent(intent(phase="INTENT_REPLAY"), "agent-a")
                result = classify(map_local_error(str(caught.exception)),
                                  "INTENT_REPLAY", False)
                self.assertTrue(result["valid"])
                self.assertEqual("ASSUMPTION_BOUND_EXCEEDED", result["localTerminal"])
                self.assertFalse(result["authoritativeResourceDecision"])
                self.assertFalse(result["commitEffectProvenAbsent"])
                self.assertFalse(result["eligibleForDeadlineSuccess"])
                self.assertEqual(0, sum(e["event"] == "COMMIT_APPLIED"
                                        for e in instance.audit()))
            finally:
                instance.close()

    def test_if_commit_may_have_been_sent_problem_requires_recovery(self):
        result = classify(PROBLEM, "INTENT_REPLAY", True)
        self.assertTrue(result["valid"])
        self.assertEqual("RECOVERY_REQUIRED", result["localTerminal"])
        self.assertFalse(result["commitEffectProvenAbsent"])
        localized = dict(PROBLEM, title="预约已过期")
        self.assertTrue(classify(localized, "INTENT_REPLAY", False)["valid"])

    def test_status_alone_or_wrong_phase_cannot_be_promoted_to_authority(self):
        variants = (
            {"type": "urn:other", "title": "Reservation expired", "status": 410},
            {"type": PROBLEM["type"], "title": "Reservation expired", "status": 409},
            {"type": PROBLEM["type"], "title": "Reservation expired", "status": 410,
             "resourceRejected": True},
        )
        for problem in variants:
            self.assertFalse(classify(problem, "INTENT_REPLAY", False)["valid"])
        self.assertFalse(classify(PROBLEM, "INTENT_INITIAL", False)["valid"])
        self.assertFalse(classify(PROBLEM, "INTENT_REPLAY", 0)["valid"])
        with self.assertRaises(ValueError):
            map_local_error("IDEMPOTENCY_CONFLICT")

    def test_current_openapi_has_not_adopted_option_c(self):
        source = (ROOT / "negotiation.openapi.yaml").read_text(encoding="utf-8")
        intent = source.split("/rdinp/v0.5/negotiations/{negotiationId}/intents/{phaseId}:", 1)[1]
        intent = intent.split("/rdinp/v0.5/negotiations/{negotiationId}/commits/{phaseId}:", 1)[0]
        self.assertNotIn("'410':", intent)


if __name__ == "__main__":
    unittest.main()
