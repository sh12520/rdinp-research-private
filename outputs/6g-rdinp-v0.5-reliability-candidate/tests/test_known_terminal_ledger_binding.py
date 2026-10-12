"""Local co-record negatives; no signature, timing or independent effect proof."""

import hashlib
import datetime
import json
import tempfile
import unittest
from pathlib import Path

from known_terminal_ledger_binding import audit_known_terminal_ledger_binding
from resource_ledger import ResourceLedger
from tests.test_negotiation_message_pair import PLAN_RAW, encode
from tests.test_negotiation_message_transcript import transcript
from tests.test_negotiation_terminal_trace import load_trace


class KnownTerminalLedgerBindingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "ledger.sqlite"

    def build(self, reject=False):
        candidate = ResourceLedger(
            self.path.with_name("rejected.sqlite" if reject else "committed.sqlite"),
            100 if reject else 1000, 100 if reject else 2000,
            "a" * 64, PLAN_RAW, "agent-s", clock=lambda: 1000000000,
            wall_clock=lambda: datetime.datetime(2026, 9, 24),
            boot_id="synthetic-boot")
        self.addCleanup(candidate.close)
        pairs = []
        offer = None
        for request_raw, response_raw in transcript(reject):
            request, response = json.loads(request_raw), json.loads(response_raw)
            if request["messageType"] == "INTENT_REQUEST":
                body = candidate.handle_intent(request, "agent-c")
                offer = body
            else:
                request["body"] = {
                    field: offer[field] for field in (
                        "reservationId", "resourceEpoch", "fencingToken", "decisionDigest")}
                body = candidate.handle_commit(request, "agent-c")
            request_raw = encode(request)
            response["body"] = body
            response["requestPayloadSha256"] = hashlib.sha256(request_raw).hexdigest()
            pairs.append((request_raw, encode(response)))
        trace = load_trace("rejected-synthetic-trace.json" if reject else
                           "committed-synthetic-trace.json")
        for phase, (request_raw, response_raw) in zip(trace["phases"], pairs):
            request, response = json.loads(request_raw), json.loads(response_raw)
            phase["requestAttemptsSent"] = request["messageAttempt"]
            phase["responseToAttempt"] = request["messageAttempt"]
            phase["responseDigest"] = response["body"][
                "decisionDigest" if response["messageType"] == "INTENT_DECISION"
                else "receiptDigest"]
            if request["messageType"] == "COMMIT_REQUEST":
                phase["boundDecisionDigest"] = request["body"]["decisionDigest"]
        return candidate, trace, pairs

    def check(self, candidate, trace, pairs):
        return audit_known_terminal_ledger_binding(PLAN_RAW, encode(trace), pairs, candidate)

    def test_committed_and_rejected_co_records_match_without_qualification(self):
        for reject in (False, True):
            with self.subTest(reject=reject):
                candidate, trace, pairs = self.build(reject)
                result = self.check(candidate, trace, pairs)
                self.assertTrue(result["valid"], result["errors"])
                self.assertTrue(result["traceMessageBindingVerified"])
                self.assertTrue(result["ledgerTraceCoRecordConsistent"])
                self.assertFalse(result["resourceEffectsIndependentlyVerified"])
                self.assertFalse(result["signatureVerified"])
                self.assertFalse(result["hostEvidenceQualified"])
                self.assertFalse(result["fullProtocolQualified"])

    def test_missing_durable_effect_event_is_detected(self):
        candidate, trace, pairs = self.build()
        candidate.db.execute("DELETE FROM audit WHERE event='COMMIT_APPLIED'")
        result = self.check(candidate, trace, pairs)
        self.assertFalse(result["valid"])
        self.assertIn("durable resource event multiset differs", " ".join(result["errors"]))

    def test_missing_durable_request_attempt_is_detected(self):
        candidate, trace, pairs = self.build()
        candidate.db.execute("DELETE FROM request_attempts WHERE phase_id='INTENT_REPLAY'")
        result = self.check(candidate, trace, pairs)
        self.assertFalse(result["valid"])
        self.assertIn("durable selected request attempts differ", " ".join(result["errors"]))

    def test_changed_decision_body_is_detected(self):
        candidate, trace, pairs = self.build(True)
        body = json.loads(candidate.db.execute(
            "SELECT decision_body FROM negotiations").fetchone()[0])
        body["reason"] = "RESOURCE_EPOCH_CHANGED"
        candidate.db.execute("UPDATE negotiations SET decision_body=?", (json.dumps(body),))
        result = self.check(candidate, trace, pairs)
        self.assertFalse(result["valid"])
        self.assertIn("durable decision body/context differs", " ".join(result["errors"]))

    def test_malformed_durable_decision_fails_closed(self):
        candidate, trace, pairs = self.build(True)
        candidate.db.execute("UPDATE negotiations SET decision_body='{'")
        result = self.check(candidate, trace, pairs)
        self.assertFalse(result["valid"])
        self.assertIn("durable co-record cannot be decoded", " ".join(result["errors"]))

    def test_wrong_type_durable_decision_fails_closed(self):
        candidate, trace, pairs = self.build(True)
        candidate.db.execute("UPDATE negotiations SET decision_body='[]'")
        result = self.check(candidate, trace, pairs)
        self.assertFalse(result["valid"])
        self.assertIn("durable decision body/context differs", " ".join(result["errors"]))

    def test_different_ledger_identity_fails_closed(self):
        candidate, trace, pairs = self.build()
        candidate.db.execute("UPDATE negotiations SET intent_id='other-intent'")
        result = self.check(candidate, trace, pairs)
        self.assertFalse(result["valid"])

    def test_recovery_terminal_cannot_be_upgraded_by_later_ledger_commit(self):
        candidate, trace, pairs = self.build()
        trace["terminal"] = "RECOVERY_REQUIRED"
        trace["terminalAtMs"] = 1438
        trace["phases"] = trace["phases"][:3]
        trace["phases"][2].update({"completedAtMs": None, "responseToAttempt": None,
                                  "responseDigest": None, "resultKind": None})
        trace["resourceEffects"]["disposition"] = "UNKNOWN"
        partial_pairs = pairs[:2] + [(pairs[2][0], None)]
        result = self.check(candidate, trace, partial_pairs)
        self.assertFalse(result["valid"])
        self.assertFalse(result["ledgerTraceCoRecordConsistent"])
        self.assertFalse(result["resourceEffectsIndependentlyVerified"])


if __name__ == "__main__":
    unittest.main()
