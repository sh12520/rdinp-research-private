"""Same supplied inputs joined to signatures, finite trace/loss and SQLite co-records."""
import copy
import hashlib
import json
import sqlite3
import unittest
from pathlib import Path
from unittest.mock import patch

import signed_trace_resource_evidence_v1 as joint
import complete_negotiation_evidence_v1 as legacy
from jcs_integer_profile import canonicalize
from tests import test_signed_client_exchanges_v1 as exchange_tests
from tests import test_negotiation_terminal_trace as trace_fixtures

JWS, COSE = exchange_tests.JWS, exchange_tests.COSE


@unittest.skipUnless(exchange_tests.NODE, "Node memory-only signer unavailable; no signed join evidence")
class SignedTraceResourceEvidenceV1Tests(unittest.TestCase):
    def setUp(self):
        self.source = exchange_tests.SignedClientExchangesV1Tests(methodName="runTest")
        self.source.setUp()
        self.addCleanup(self.source.doCleanups)
        self.fixture = self.source.fixture
        self.cache = {}

    def exchange_args(self, data):
        return [data[0], data[2], data[3], data[5], data[7], *data[8:11]]

    def refresh(self, data):
        trace = json.loads(data[1])
        for phase, (q, s), history in zip(trace["phases"], data[2], data[3]):
            request = json.loads(q)
            phase["requestAttemptsSent"] = len(history)
            phase["responseToAttempt"] = None if s is None else request["messageAttempt"]
            if s is not None:
                response = json.loads(s)
                field = "decisionDigest" if response["messageType"] == "INTENT_DECISION" else "receiptDigest"
                phase["responseDigest"] = response["body"][field]
            if request["messageType"] == "COMMIT_REQUEST":
                phase["boundDecisionDigest"] = request["body"]["decisionDigest"]
        data[1] = canonicalize(trace)
        return data

    def build(self, q=JWS, s=COSE, reject=False):
        key = q, s, reject
        if key not in self.cache:
            args = self.source.vector(q, s, reject)
            trace = trace_fixtures.load_trace("rejected-synthetic-trace.json" if reject else "committed-synthetic-trace.json")
            data = [args[0], canonicalize(trace), args[1], args[2],
                [[False] for _ in args[1]], args[3], [[False] for _ in args[1]],
                args[4], *args[5:], self.fixture.ledgers[-1]]
            self.refresh(data)
            self.cache[key] = data
        original = self.cache[key]
        return copy.deepcopy(original[:-1]) + [original[-1]]

    def extra(self, data, index=0, persist=True, dropped=False):
        args = self.exchange_args(data)
        request = self.source.extra(args, index)
        data[3][index].append(request)
        data[4][index].append(dropped)
        if not dropped:
            response = self.source.reply(args, index, request)
            if persist:
                handler = data[-1].handle_intent if index < 2 else data[-1].handle_commit
                self.assertEqual(json.loads(response)["body"], handler(json.loads(request), "agent-c"))
            data[5][index].append([request, [response]])
            data[6][index].append(True)
        return self.refresh(data)

    def audit(self, data, wants=True):
        result = joint.audit_signed_trace_resource_evidence_bytes(*data)
        self.assertEqual(wants, result["valid"], result["errors"])
        for name in joint.FALSE_GATES:
            self.assertIs(result[name], False, name)
        self.assertFalse(result["nodeResourceSnapshotReplayEquivalent"])
        self.assertEqual("UNKNOWN", result["remoteResourceOutcome"])
        if not wants:
            self.assertIsNone(result["localPrefixCandidateTerminal"])
            self.assertFalse(result["localCandidateTerminalDerived"])
            self.assertFalse(result["localResourceCoRecordConsistent"])
            self.assertFalse(result["atomicSnapshotBindingVerified"])
            self.assertNotIn("manifest", result)
        return result

    def old(self, data):
        return legacy.audit_complete_negotiation_evidence_bytes(*data[:7], data[-1])

    def test_all_formats_commit_reject_and_no_source_ledger_mutation(self):
        for q in (JWS, COSE):
            for s in (JWS, COSE):
                for reject in (False, True):
                    with self.subTest(q=q, s=s, reject=reject):
                        data = self.build(q, s, reject)
                        dump = list(data[-1].db.iterdump())
                        result = self.audit(data)
                        self.assertTrue(result["allSuppliedMessageSignaturesVerified"])
                        self.assertTrue(result["localResourceCoRecordConsistent"])
                        self.assertTrue(result["atomicSnapshotBindingVerified"])
                        self.assertEqual("RESOURCE_REJECTED" if reject else "RESOURCE_COMMITTED", result["localTraceTerminal"])
                        self.assertEqual(dump, list(data[-1].db.iterdump()))
                        self.assertEqual(hashlib.sha256(canonicalize(result["manifest"])).hexdigest(), result["manifestJcsSha256"])

    def test_nonselected_arrivals_in_every_phase_require_persistence(self):
        for format in (JWS, COSE):
            data = self.build(format, format)
            for index in range(4):
                self.extra(data, index)
            result = self.audit(data)
            self.assertTrue(result["resourceEvidenceAudit"]["allArrivedAttemptsCoRecorded"])
            self.assertEqual([2]*4, [len(p["arrivals"]) for p in result["manifest"]["phases"]])
            self.assertEqual(16, result["signedExchangeAudit"]["suppliedMessageOccurrences"])

    def test_signed_exchange_success_cannot_bypass_missing_durable_nonselected_attempt(self):
        data = self.extra(self.build(), persist=False)
        self.assertTrue(joint.signed_gate.audit_signed_client_exchanges_bytes(*self.exchange_args(data))["valid"])
        result = self.audit(data, False)
        self.assertTrue(result["traceLossAudit"]["valid"])
        self.assertIn("complete arrived attempt set differs", " ".join(result["errors"]))
        self.assertTrue(result["signedExchangeAudit"]["localCandidateTerminalDerived"])

    def test_old_joint_accepts_bad_nonselected_response_but_signed_join_rejects(self):
        for format in (JWS, COSE):
            data = self.extra(self.build(format, format))
            q, replies = data[5][0][-1]
            response = json.loads(replies[0])
            response["createdAt"] = "2026-09-24T00:00:01Z"
            data[5][0][-1] = [q, [canonicalize(response)]]
            self.assertTrue(self.old(data)["valid"])
            result = self.audit(data, False)
            self.assertIsNone(result["resourceEvidenceAudit"])
            self.assertIn("signature", " ".join(result["errors"]))

    def test_dropped_requests_are_signed_but_do_not_require_persistence(self):
        for format in (JWS, COSE):
            data = self.extra(self.build(format, format), dropped=True)
            self.assertTrue(self.audit(data)["requestLossBoundsHeldInGivenTrace"])
            request = json.loads(data[3][0][-1])
            request["createdAt"] = "2026-09-24T00:00:01Z"
            data[3][0][-1] = canonicalize(request)
            self.assertTrue(self.old(data)["valid"])
            self.audit(data, False)

    def test_loss_labels_cannot_hide_delivered_selected_response_or_missing_arrival(self):
        original = self.build()
        data = copy.deepcopy(original[:-1]) + [original[-1]]
        data[6][2] = [True]
        result = self.audit(data, False)
        self.assertTrue(result["signedExchangeAudit"]["valid"])
        self.assertIn("not a delivered response", " ".join(result["errors"]))
        data = copy.deepcopy(original[:-1]) + [original[-1]]
        data[4][1] = [True]
        result = self.audit(data, False)
        self.assertIn("exact delivered request multiset", " ".join(result["errors"]))

    def test_duplicate_occurrences_cost_budget_not_multiple_durable_effects_and_finite_bound_may_fail(self):
        for count, labels in ((3, [True, True, False]), (4, [True, True, True, False])):
            data = self.build()
            data[3][0] *= count
            data[4][0] *= count
            data[5][0] *= count
            data[6][0] = labels
            self.refresh(data)
            result = self.audit(data)
            self.assertEqual(count == 3, result["responseLossBoundsHeldInGivenTrace"])
            self.assertTrue(result["localResourceCoRecordConsistent"])
            self.assertEqual(count, len(result["manifest"]["phases"][0]["arrivals"]))
            self.assertEqual(1, data[-1].db.execute("SELECT count(*) FROM audit WHERE event='COMMIT_APPLIED'").fetchone()[0])
        data = self.build()
        for attempt in (2,3,4):
            request = self.source.extra(self.exchange_args(data), 0, attempt)
            data[3][0].append(request)
            data[4][0].append(True)
        self.refresh(data)
        result = self.audit(data)
        self.assertFalse(result["requestLossBoundsHeldInGivenTrace"])
        self.assertTrue(result["responseLossBoundsHeldInGivenTrace"])
        self.assertTrue(result["localResourceCoRecordConsistent"])

    def test_trace_binding_and_known_candidate_are_not_promoted_from_crypto_alone(self):
        original = self.build()
        for mode in ("digest", "count", "time", "disposition", "missing-ledger"):
            data = copy.deepcopy(original[:-1]) + [original[-1]]
            trace = json.loads(data[1])
            if mode == "digest": trace["phases"][0]["responseDigest"] = "b"*64
            elif mode == "count": trace["phases"][0]["requestAttemptsSent"] = 2
            elif mode == "time": trace["terminalAtMs"] = 1906
            elif mode == "disposition": trace["resourceEffects"]["disposition"] = "UNKNOWN"
            else: data[-1] = None
            if mode == "time": trace["phases"][3]["completedAtMs"] = 1907
            data[1] = canonicalize(trace)
            result = self.audit(data, False)
            self.assertTrue(result["signedExchangeAudit"]["valid"])

    def recovery(self, data, count=3):
        trace = json.loads(data[1])
        trace.update(terminal="RECOVERY_REQUIRED", terminalAtMs=1438 if count==3 else 1908)
        trace["phases"] = trace["phases"][:count]
        trace["phases"][-1].update(completedAtMs=None, responseToAttempt=None, responseDigest=None, resultKind=None)
        trace["resourceEffects"]["disposition"] = "UNKNOWN"
        for index in (2,3,4,5,6): data[index] = data[index][:count]
        data[2][-1][1] = None
        data[4][-1] = [True]
        data[5][-1] = []
        data[6][-1] = []
        data[1] = canonicalize(trace)
        return data

    def test_pending_commit_recovery_can_join_trace_loss_but_never_later_known_server_effect(self):
        for format in (JWS, COSE):
            for count in (3,4):
                data = self.recovery(self.build(format, format), count)
                ledger = data[-1]
                data[-1] = None
                result = self.audit(data)
                self.assertEqual("RECOVERY_REQUIRED", result["localTraceTerminal"])
                self.assertIsNone(result["localPrefixCandidateTerminal"])
                self.assertFalse(result["localResourceCoRecordConsistent"])
                self.assertIsNone(result["resourceEvidenceAudit"])
                self.assertIsNone(result["manifest"]["resourceSnapshotManifestJcsSha256"])
                # A supplied generated reply marked lost still cannot select itself.
                response = self.build(format, format)[2][count-1][1]
                data[4][-1] = [False]
                data[5][-1] = [[data[2][-1][0], [response]]]
                data[6][-1] = [True]
                generated = self.audit(data)
                self.assertIsNone(generated["localPrefixCandidateTerminal"])
                self.assertFalse(generated["localCandidateTerminalDerived"])
                self.assertFalse(generated["localResourceCoRecordConsistent"])
                data[-1] = ledger
                self.audit(data, False)

    def test_cross_phase_signed_intent_conflict_is_recovery_not_resource_rejection(self):
        for format in (JWS, COSE):
            data = self.build(format, format, True)
            body = copy.deepcopy(json.loads(data[2][1][1])["body"])
            body["reason"] = "RESOURCE_EPOCH_CHANGED"
            response = self.source.reply(self.exchange_args(data), 1, data[2][1][0], changes={"body":body})
            data[2][1][1] = response
            data[5][1] = [[data[2][1][0], [response]]]
            trace = json.loads(data[1])
            trace["terminal"] = "RECOVERY_REQUIRED"
            trace["resourceEffects"]["disposition"] = "UNKNOWN"
            data[1] = canonicalize(trace)
            data[-1] = None
            self.refresh(data)
            result = self.audit(data)
            self.assertEqual("RECOVERY_REQUIRED", result["localPrefixCandidateTerminal"])
            self.assertFalse(result["localCandidateTerminalDerived"])
            self.assertFalse(result["localResourceCoRecordConsistent"])

    def test_manifest_binds_raw_trace_roster_loss_and_snapshot_without_authenticating_them(self):
        data = self.build()
        original = self.audit(data)
        self.assertEqual(original["manifestJcsSha256"], self.audit(data)["manifestJcsSha256"])
        data[1] = json.dumps(json.loads(data[1]), indent=2, ensure_ascii=False).encode()
        reformatted = self.audit(data)
        self.assertNotEqual(original["manifestJcsSha256"], reformatted["manifestJcsSha256"])
        self.assertEqual(original["manifest"]["callerBindingsWireSha256"], hashlib.sha256(data[7]).hexdigest())
        self.assertIsNotNone(reformatted["manifest"]["resourceSnapshotManifestJcsSha256"])

    def test_one_resource_snapshot_is_retained_and_later_deletion_is_not_hidden(self):
        data = self.build()
        ledger = data[-1]
        ledger.db.execute("PRAGMA journal_mode=WAL")
        writer = sqlite3.connect(ledger.db.execute("PRAGMA database_list").fetchone()[2], isolation_level=None)
        self.addCleanup(writer.close)
        original = legacy.v2.audit_known_terminal_ledger_binding
        def delete_after_check(*args):
            result = original(*args)
            self.assertTrue(result["valid"], result["errors"])
            writer.execute("DELETE FROM request_attempts WHERE phase_id='INTENT_INITIAL'")
            return result
        with patch.object(legacy.v2, "audit_known_terminal_ledger_binding", side_effect=delete_after_check):
            self.assertTrue(self.audit(data)["atomicSnapshotBindingVerified"])
        self.audit(data, False)

    def test_caller_list_mutation_after_signature_check_cannot_replace_manifest_evidence(self):
        data = self.extra(self.build())
        original_wire = data[5][0][-1][1][0]
        original = joint.signed_gate.audit_signed_client_exchanges_bytes
        def replace_after_signature(*args):
            result = original(*args)
            self.assertTrue(result["valid"], result["errors"])
            response = json.loads(original_wire)
            response["createdAt"] = "2026-09-24T00:00:01Z"
            data[5][0][-1][1][0] = canonicalize(response)
            return result
        with patch.object(joint.signed_gate, "audit_signed_client_exchanges_bytes", side_effect=replace_after_signature):
            result = self.audit(data)
        self.assertEqual(hashlib.sha256(original_wire).hexdigest(),
            result["manifest"]["phases"][0]["arrivals"][-1]["responseWireSha256"])
        self.audit(data, False)
        # A fresh fixture: the first branch persisted a nonselected attempt.
        # Reusing its cached ledger while omitting that row correctly rejects.
        data = self.build(COSE, JWS)
        def replace_loss_after_signature(*args):
            result = original(*args)
            data[6][0][0] = True
            data[4][0][0] = True
            return result
        with patch.object(joint.signed_gate, "audit_signed_client_exchanges_bytes", side_effect=replace_loss_after_signature):
            result = self.audit(data)
        self.assertFalse(result["manifest"]["phases"][0]["requestSends"][0]["dropped"])
        self.assertFalse(result["manifest"]["phases"][0]["arrivals"][0]["responseDropped"])
        self.audit(data, False)

    def test_source_pin_drift_and_native_input_guards_fail_before_resource_read(self):
        data = self.build()
        original = Path.read_bytes
        for name in joint.PINS:
            with self.subTest(pin=name):
                def drift(path, _name=name):
                    raw = original(path)
                    return raw+b" " if path.resolve()==(joint.ROOT/_name).resolve() else raw
                with patch.object(Path, "read_bytes", drift):
                    result = self.audit(data, False)
                self.assertIsNone(result["signedExchangeAudit"])
                self.assertIsNone(result["resourceEvidenceAudit"])
        for field, value in ((1, None), (1, b"x"*(joint.MAX_MESSAGE_BYTES+1)),
                             (4, None), (4, [[1],[False],[False],[False]]),
                             (6, [[0],[False],[False],[False]]),
                             (6, [[],[False],[False],[False]])):
            bad = copy.deepcopy(data[:-1]) + [data[-1]]
            bad[field] = value
            result = self.audit(bad, False)
            self.assertIsNone(result["signedExchangeAudit"])
        data[-1].db.execute("BEGIN IMMEDIATE")
        self.audit(data, False)
        self.assertTrue(data[-1].db.in_transaction)
        data[-1].db.rollback()


if __name__ == "__main__":
    unittest.main()

