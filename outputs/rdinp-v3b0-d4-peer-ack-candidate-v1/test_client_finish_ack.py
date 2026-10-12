import json
from pathlib import Path
import unittest

from jsonschema import Draft202012Validator

from client_finish_ack import CandidateAckObserver


OUTPUTS = Path(__file__).resolve().parents[1]
SCHEMA_PATH = OUTPUTS / (
    "rdinp-v3b0-clock-qualification-v3-trial-finish-collision-ack-candidate.schema.json"
)
REQUEST_ID = "a" * 64


def load_validator():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def collision_ack(request_id=REQUEST_ID, response_attempt=1,
                  probes=3, evaluations=0):
    return {
        "protocol": "6G-RDINP",
        "version": "v3b0q-qualification-v3",
        "type": "B0_TRIAL_FINISH_ACK",
        "trialFinishRequestId": request_id,
        "responseToAttempt": response_attempt,
        "accepted": False,
        "reason": "PROBE_ATTEMPT_CONTENT_COLLISION",
        "observedProbeAttempts": probes,
        "observedLifecycleEvaluations": evaluations,
    }


class CandidateClientAckTests(unittest.TestCase):
    def setUp(self):
        self.validator = load_validator()

    def observer(self, attempts=(1, 2), deadline=100):
        return CandidateAckObserver(REQUEST_ID, attempts, deadline, self.validator)

    def test_correlated_collision_ack_confirms_peer_reason_before_deadline(self):
        client = self.observer()
        status = client.observe_ack(collision_ack(response_attempt=2), 99)
        self.assertEqual(status, "FIRST_CORRELATED_COLLISION_ACK")
        self.assertEqual(client.local_terminal, "PEER_CONFIRMED_PROBE_COLLISION")
        self.assertEqual(client.peer_terminal, "PROBE_ATTEMPT_CONTENT_COLLISION")
        self.assertTrue(client.evidence_valid)

    def test_ack_at_exact_deadline_is_not_timely_peer_confirmation(self):
        client = self.observer()
        status = client.observe_ack(collision_ack(), 100)
        self.assertEqual(status, "LATE_CORRELATED_ACK_EVIDENCE_ONLY")
        self.assertEqual(client.local_terminal, "PEER_OUTCOME_UNCONFIRMED")
        self.assertIsNone(client.peer_terminal)
        self.assertIsNotNone(client.late_peer_evidence)

    def test_missing_ack_latches_only_local_unknown_outcome(self):
        client = self.observer()
        transition = client.advance_to(100)
        self.assertEqual(transition, "LOCAL_DEADLINE_UNCONFIRMED")
        self.assertEqual(client.local_terminal, "PEER_OUTCOME_UNCONFIRMED")
        self.assertIsNone(client.peer_terminal)

    def test_wrong_request_id_does_not_confirm_or_consume_terminal(self):
        client = self.observer()
        status = client.observe_ack(collision_ack(request_id="b" * 64), 50)
        self.assertEqual(status, "UNCORRELATED_ACK")
        self.assertIsNone(client.local_terminal)
        self.assertTrue(client.evidence_valid)

    def test_unsent_response_attempt_does_not_confirm(self):
        client = self.observer(attempts=(1, 2))
        status = client.observe_ack(collision_ack(response_attempt=3), 50)
        self.assertEqual(status, "UNCORRELATED_ACK")
        self.assertIsNone(client.local_terminal)

    def test_retry_ack_rebind_is_idempotent_when_semantics_match(self):
        client = self.observer()
        self.assertEqual(
            client.observe_ack(collision_ack(response_attempt=1), 50),
            "FIRST_CORRELATED_COLLISION_ACK",
        )
        latched = dict(client.semantic_ack)
        self.assertEqual(
            client.observe_ack(collision_ack(response_attempt=2), 60),
            "IDEMPOTENT_TERMINAL_ACK_REPLAY",
        )
        self.assertEqual(client.semantic_ack, latched)
        self.assertTrue(client.evidence_valid)

    def test_changed_semantic_terminal_is_detected_but_not_rewritten(self):
        client = self.observer()
        client.observe_ack(collision_ack(probes=3), 50)
        latched = dict(client.semantic_ack)
        status = client.observe_ack(collision_ack(probes=4, response_attempt=2), 60)
        self.assertEqual(status, "TERMINAL_ACK_SEMANTIC_CONFLICT")
        self.assertEqual(client.semantic_ack, latched)
        self.assertFalse(client.evidence_valid)

    def test_malformed_ack_fails_candidate_evidence_closed(self):
        client = self.observer()
        ack = collision_ack()
        ack["unregistered"] = True
        status = client.observe_ack(ack, 50)
        self.assertEqual(status, "MALFORMED_CANDIDATE_ACK")
        self.assertIsNone(client.local_terminal)
        self.assertFalse(client.evidence_valid)

    def test_time_must_be_monotonic(self):
        client = self.observer()
        client.advance_to(20)
        with self.assertRaises(ValueError):
            client.observe_ack(collision_ack(), 19)

    def test_terminal_remains_absorbing_after_late_duplicate(self):
        client = self.observer()
        client.observe_ack(collision_ack(response_attempt=1), 50)
        latched = dict(client.semantic_ack)
        status = client.observe_ack(collision_ack(response_attempt=2), 120)
        self.assertEqual(status, "IDEMPOTENT_TERMINAL_ACK_REPLAY")
        self.assertEqual(client.local_terminal, "PEER_CONFIRMED_PROBE_COLLISION")
        self.assertEqual(client.semantic_ack, latched)

    def test_conflicting_late_peer_evidence_is_detected_without_rewriting_local_terminal(self):
        client = self.observer()
        client.advance_to(100)
        first_status = client.observe_ack(collision_ack(probes=3), 101)
        second_status = client.observe_ack(collision_ack(probes=4), 102)
        self.assertEqual(first_status, "LATE_CORRELATED_ACK_EVIDENCE_ONLY")
        self.assertEqual(second_status, "LATE_ACK_SEMANTIC_CONFLICT")
        self.assertEqual(client.local_terminal, "PEER_OUTCOME_UNCONFIRMED")
        self.assertEqual(client.late_peer_evidence["observedProbeAttempts"], 3)
        self.assertFalse(client.evidence_valid)


if __name__ == "__main__":
    unittest.main(verbosity=2)
