"""Joint local evidence controls; fixtures and all qualifications are synthetic."""

import hashlib
import json
import sqlite3
import unittest
from unittest.mock import patch

import complete_negotiation_evidence_v1 as joint
import known_terminal_ledger_binding_v3 as v3
from bidirectional_exchange_loss_binding import audit_trace_bidirectional_loss_histories_bytes
from jcs_integer_profile import canonicalize
from negotiation_message import compute_response_digest
from tests import test_known_terminal_ledger_binding as fixtures
from tests.test_negotiation_message_pair import PLAN_RAW, encode, next_attempt


class CompleteNegotiationEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.KnownTerminalLedgerBindingTests(methodName="runTest")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def build(self, reject=False):
        ledger, trace, pairs = self.fixture.build(reject)
        histories = [[request] for request, _ in pairs]
        drops = [[False] for _ in pairs]
        arrivals = [[(request, [response])] for request, response in pairs]
        response_drops = [[False] for _ in pairs]
        return ledger, trace, pairs, histories, drops, arrivals, response_drops

    def audit(self, data):
        ledger, trace, pairs, histories, drops, arrivals, response_drops = data
        return joint.audit_complete_negotiation_evidence_bytes(
            PLAN_RAW, encode(trace), pairs, histories, drops,
            arrivals, response_drops, ledger)

    def extra_request(self, data, phase_index=0):
        request = json.loads(next_attempt(data[2][phase_index][0], 2))
        request["messageId"] = "00000000-0000-4000-8000-000000000097"
        request["signature"]["nonce"] = "synthetic-extra-request"
        return encode(request)

    def extra_attempt(self, data, persist=False, phase_index=0):
        ledger, trace, pairs, histories, drops, arrivals, response_drops = data
        request_raw = self.extra_request(data, phase_index)
        response = json.loads(pairs[phase_index][1])
        response.update({"responseToAttempt": 2,
                         "messageId": "00000000-0000-4000-8000-000000000099",
                         "requestPayloadSha256": hashlib.sha256(request_raw).hexdigest()})
        response["signature"]["nonce"] = "synthetic-extra-response"
        response["signature"]["value"] = "eyJhbGciOiJFZERTQSJ9..c3ludGhldGlj99"
        response_raw = encode(response)
        if persist:
            handler = ledger.handle_intent if phase_index < 2 else ledger.handle_commit
            self.assertEqual(response["body"], handler(json.loads(request_raw), "agent-c"))
        histories[phase_index].append(request_raw)
        drops[phase_index].append(False)
        arrivals[phase_index].append((request_raw, [response_raw]))
        response_drops[phase_index].append(True)
        trace["phases"][phase_index]["requestAttemptsSent"] = 2
        return request_raw, response_raw

    def test_known_committed_and_rejected_joint_evidence(self):
        for reject in (False, True):
            with self.subTest(reject=reject):
                result = self.audit(self.build(reject))
                self.assertTrue(result["valid"], result["errors"])
                self.assertTrue(result["atomicSnapshotBindingVerified"])
                self.assertTrue(result["allArrivedAttemptsCoRecorded"])
                self.assertTrue(result["allGeneratedBusinessResponsesCoRecorded"])
                self.assertEqual(2 if reject else 4, len(result["manifest"]["phases"]))
                for name in ("captureProvenanceVerified", "lossObservationProvenanceVerified",
                             "snapshotSourceAuthenticated", "signatureVerified",
                             "serverClockQualified", "deadlineIndependentlyVerified",
                             "resourceEffectsIndependentlyVerified", "hostEvidenceQualified",
                             "futureLossBoundQualified", "fullProtocolQualified"):
                    self.assertFalse(result[name], name)

    def test_individual_auditors_accept_missing_nonselected_attempt_but_join_rejects(self):
        data = self.build()
        self.extra_attempt(data)
        ledger, trace, pairs, histories, drops, arrivals, response_drops = data
        # Executable reproduction of the gap in the two prior separate checks.
        self.assertTrue(v3.audit_known_terminal_ledger_binding(
            PLAN_RAW, encode(trace), pairs, ledger)["valid"])
        self.assertTrue(audit_trace_bidirectional_loss_histories_bytes(
            PLAN_RAW, encode(trace), pairs, histories, drops, arrivals,
            response_drops)["valid"])
        result = self.audit(data)
        self.assertFalse(result["valid"])
        self.assertIn("complete arrived attempt set differs", " ".join(result["errors"]))

    def test_nonselected_persisted_attempt_is_included(self):
        data = self.build()
        self.extra_attempt(data, persist=True)
        result = self.audit(data)
        self.assertTrue(result["valid"], result["errors"])
        self.assertEqual(2, len(result["manifest"]["phases"][0]["arrivals"]))

    def test_omitted_persisted_attempt_rejects_claimed_complete_history(self):
        data = self.build()
        data[0].handle_intent(json.loads(self.extra_request(data)), "agent-c")
        result = self.audit(data)
        self.assertFalse(result["valid"])
        self.assertFalse(result["allArrivedAttemptsCoRecorded"])

    def test_dropped_request_does_not_require_persistence(self):
        data = self.build()
        raw = self.extra_request(data)
        data[3][0].append(raw)
        data[4][0].append(True)
        data[1]["phases"][0]["requestAttemptsSent"] = 2
        result = self.audit(data)
        self.assertTrue(result["valid"], result["errors"])

    def test_same_attempt_multiple_arrivals_need_one_row_not_multiple_effects(self):
        data = self.build()
        data[3][0] *= 3
        data[4][0] *= 3
        data[5][0] *= 3
        data[6][0] = [True, True, False]
        data[1]["phases"][0]["requestAttemptsSent"] = 3
        result = self.audit(data)
        self.assertTrue(result["valid"], result["errors"])
        self.assertEqual(3, len(result["manifest"]["phases"][0]["arrivals"]))

    def test_alternate_nonselected_business_result_is_detected(self):
        data = self.build(True)
        self.extra_attempt(data, persist=True)
        request_raw, replies = data[5][0][-1]
        response = json.loads(replies[0])
        response["body"]["reason"] = "RESOURCE_EPOCH_CHANGED"
        response["body"]["decisionDigest"] = compute_response_digest(response)
        data[5][0][-1] = (request_raw, [encode(response)])
        standalone = audit_trace_bidirectional_loss_histories_bytes(
            PLAN_RAW, encode(data[1]), data[2], *data[3:])
        self.assertTrue(standalone["valid"], standalone["errors"])
        result = self.audit(data)
        self.assertFalse(result["valid"])
        self.assertFalse(result["allGeneratedBusinessResponsesCoRecorded"])
        self.assertIn("business response differs", " ".join(result["errors"]))

    def test_finite_loss_bound_failure_does_not_become_inconsistent_or_qualified(self):
        data = self.build()
        data[3][0] *= 4
        data[4][0] *= 4
        data[5][0] *= 4
        data[6][0] = [True, True, True, False]
        data[1]["phases"][0]["requestAttemptsSent"] = 4
        result = self.audit(data)
        self.assertTrue(result["valid"], result["errors"])
        self.assertFalse(result["responseLossBoundsHeldInGivenTrace"])
        self.assertFalse(result["futureLossBoundQualified"])
        self.assertFalse(result["fullProtocolQualified"])

    def test_nonselected_commit_receipt_must_match_durable_receipt(self):
        data = self.build()
        self.extra_attempt(data, persist=True, phase_index=2)
        self.assertTrue(self.audit(data)["valid"])
        request_raw, replies = data[5][2][-1]
        response = json.loads(replies[0])
        response["body"]["currentResourceEpoch"] += 1
        response["body"]["receiptDigest"] = compute_response_digest(response)
        data[5][2][-1] = (request_raw, [encode(response)])
        standalone = audit_trace_bidirectional_loss_histories_bytes(
            PLAN_RAW, encode(data[1]), data[2], *data[3:])
        self.assertTrue(standalone["valid"], standalone["errors"])
        result = self.audit(data)
        self.assertFalse(result["valid"])
        self.assertIn("business response differs", " ".join(result["errors"]))

    def test_wrong_snapshot_configuration_is_rejected(self):
        data = self.build()
        data[0].db.execute("UPDATE metadata SET responder_id='other-agent'")
        result = self.audit(data)
        self.assertFalse(result["valid"])
        self.assertFalse(result["snapshotReadEstablished"])
        self.assertIn("snapshot metadata differs", " ".join(result["errors"]))

    def test_manifest_is_repeatable_and_binds_exact_input_bytes(self):
        data = self.build()
        original_dump = list(data[0].db.iterdump())
        result = self.audit(data)
        self.assertEqual(result["manifestJcsSha256"], self.audit(data)["manifestJcsSha256"])
        self.assertEqual(hashlib.sha256(canonicalize(result["manifest"])).hexdigest(),
                         result["manifestJcsSha256"])
        changed = joint.audit_complete_negotiation_evidence_bytes(
            PLAN_RAW, json.dumps(data[1], indent=2).encode(), data[2], *data[3:], data[0])
        self.assertTrue(changed["valid"], changed["errors"])
        self.assertNotEqual(result["manifestJcsSha256"], changed["manifestJcsSha256"])
        self.assertEqual(original_dump, list(data[0].db.iterdump()))

    def test_one_snapshot_retained_across_join_queries(self):
        data = self.build()
        ledger = data[0]
        ledger.db.execute("PRAGMA journal_mode=WAL")
        writer = sqlite3.connect(ledger.db.execute("PRAGMA database_list").fetchone()[2],
                                 isolation_level=None)
        self.addCleanup(writer.close)
        original = joint.v2.audit_known_terminal_ledger_binding

        def delete_after_selected_check(*args):
            result = original(*args)
            self.assertTrue(result["valid"], result["errors"])
            writer.execute("DELETE FROM request_attempts WHERE phase_id='INTENT_INITIAL'")
            return result

        with patch.object(joint.v2, "audit_known_terminal_ledger_binding",
                          side_effect=delete_after_selected_check):
            result = self.audit(data)
        self.assertTrue(result["valid"], result["errors"])
        self.assertFalse(self.audit(data)["valid"])

    def test_recovery_is_not_upgraded_by_later_commit(self):
        data = self.build()
        ledger, trace, pairs, _, _, _, _ = data
        trace.update({"terminal": "RECOVERY_REQUIRED", "terminalAtMs": 1438})
        trace["phases"] = trace["phases"][:3]
        trace["phases"][2].update({"completedAtMs": None, "responseToAttempt": None,
                                  "responseDigest": None, "resultKind": None})
        trace["resourceEffects"]["disposition"] = "UNKNOWN"
        pairs = pairs[:2] + [(pairs[2][0], None)]
        result = joint.audit_complete_negotiation_evidence_bytes(
            PLAN_RAW, encode(trace), pairs, [[r] for r, _ in pairs],
            [[False], [False], [True]],
            [[(r, [s])] for r, s in pairs[:2]] + [[]],
            [[False], [False], []], ledger)
        self.assertFalse(result["valid"])
        self.assertIn("only known committed/rejected", " ".join(result["errors"]))
        self.assertFalse(result["fullProtocolQualified"])

    def test_active_transaction_and_malformed_observations_fail_closed(self):
        data = self.build()
        ledger = data[0]
        ledger.db.execute("BEGIN IMMEDIATE")
        result = self.audit(data)
        self.assertFalse(result["valid"])
        self.assertTrue(ledger.db.in_transaction)
        ledger.db.rollback()
        data[6][0] = [1]
        result = self.audit(data)
        self.assertFalse(result["valid"])
        self.assertFalse(result["atomicSnapshotBindingVerified"])


if __name__ == "__main__":
    unittest.main()
