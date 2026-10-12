"""Offline archive replay and tamper controls; no real capture qualification."""

import base64
import copy
import hashlib
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

import local_evidence_bundle_v1 as archive
from jcs_integer_profile import canonicalize
from tests import test_complete_negotiation_evidence_v1 as fixtures
from tests.test_negotiation_message_pair import PLAN_RAW, encode


class LocalEvidenceBundleTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.CompleteNegotiationEvidenceTests(methodName="runTest")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def export(self, data):
        ledger, trace, pairs, histories, drops, arrivals, response_drops = data
        return archive.export_local_evidence_bundle_bytes(
            PLAN_RAW, encode(trace), pairs, histories, drops, arrivals, response_drops, ledger)

    def changed_bytes(self, bundle):
        bundle["bundleJcsSha256"] = archive._bundle_digest(bundle)
        return canonicalize(bundle)

    def test_offline_committed_and_rejected_replay_without_source(self):
        for reject in (False, True):
            with self.subTest(reject=reject):
                data = self.fixture.build(reject)
                expected = self.fixture.audit(data)
                raw = self.export(data)
                digest = json.loads(raw)["bundleJcsSha256"]
                data[0].close()
                result = archive.replay_local_evidence_bundle_bytes(raw, digest)
                self.assertTrue(result["valid"], result["errors"])
                self.assertTrue(result["offlineReplayVerified"])
                self.assertTrue(result["externalBundleDigestMatched"])
                self.assertEqual(expected["manifestJcsSha256"],
                                 result["jointAudit"]["manifestJcsSha256"])
                self.assertFalse(result["archiveSourceAuthenticated"])
                self.assertFalse(result["hostEvidenceQualified"])
                self.assertFalse(result["fullProtocolQualified"])

    def test_capture_is_repeatable_and_preserves_source(self):
        data = self.fixture.build()
        source = data[0]
        dump, connection = list(source.db.iterdump()), source.db
        first = self.export(data)
        self.assertEqual(first, self.export(data))
        self.assertEqual(dump, list(source.db.iterdump()))
        self.assertIs(connection, source.db)
        self.assertFalse(source.db.in_transaction)

    def test_separate_process_replays_bundle_after_source_close(self):
        data = self.fixture.build()
        raw = self.export(data)
        digest = json.loads(raw)["bundleJcsSha256"]
        data[0].close()
        process = subprocess.run(
            [sys.executable, "-B", "local_evidence_bundle_v1.py", "--bundle", "-",
             "--expected-jcs-sha256", digest], input=raw, capture_output=True,
            cwd=archive.ROOT, timeout=30)
        self.assertEqual(0, process.returncode, process.stderr.decode())
        result = json.loads(process.stdout)
        self.assertTrue(result["offlineReplayVerified"], result["errors"])
        self.assertFalse(result["fullProtocolQualified"])

    def test_cli_rejects_malformed_input_with_nonzero_exit(self):
        process = subprocess.run(
            [sys.executable, "-B", "local_evidence_bundle_v1.py", "--bundle", "-"],
            input=b"{}", capture_output=True, cwd=archive.ROOT, timeout=30)
        self.assertEqual(1, process.returncode)
        self.assertFalse(json.loads(process.stdout)["valid"])

    def test_all_arrived_retry_rows_and_dropped_requests_roundtrip(self):
        data = self.fixture.build()
        self.fixture.extra_attempt(data, persist=True)
        data[3][1] *= 2
        data[4][1] = [True, False]
        data[1]["phases"][1]["requestAttemptsSent"] = 2
        raw = self.export(data)
        result = archive.replay_local_evidence_bundle_bytes(raw)
        self.assertTrue(result["valid"], result["errors"])
        self.assertEqual(5, len(json.loads(raw)["ledgerSnapshot"]["request_attempts"]))
        self.assertFalse(result["externalBundleDigestMatched"])

    def test_unrecorded_arrived_attempt_cannot_be_exported_as_consistent(self):
        data = self.fixture.build()
        self.fixture.extra_attempt(data)
        with self.assertRaisesRegex(ValueError, "complete arrived attempt set differs"):
            self.export(data)

    def test_finite_loss_failure_survives_replay_without_qualification(self):
        data = self.fixture.build()
        data[3][0] *= 4
        data[4][0] *= 4
        data[5][0] *= 4
        data[6][0] = [True, True, True, False]
        data[1]["phases"][0]["requestAttemptsSent"] = 4
        result = archive.replay_local_evidence_bundle_bytes(self.export(data))
        self.assertTrue(result["valid"], result["errors"])
        self.assertFalse(result["jointAudit"]["responseLossBoundsHeldInGivenTrace"])
        self.assertFalse(result["fullProtocolQualified"])

    def test_full_neighboring_negotiation_is_exported_and_rechecked(self):
        data = self.fixture.build()
        request = json.loads(data[2][0][0])
        request.update({"negotiationId": "neg-2", "intentId": "intent-2",
                        "requestId": "neighbor-request", "operationId": "neighbor-operation",
                        "messageId": "00000000-0000-4000-8000-000000000088"})
        request["signature"]["nonce"] = "synthetic-neighbor"
        data[0].handle_intent(request, "agent-c")
        bundle = json.loads(self.export(data))
        self.assertEqual(2, len(bundle["ledgerSnapshot"]["negotiations"]))
        self.assertTrue(archive.replay_local_evidence_bundle_bytes(canonicalize(bundle))["valid"])
        neighbor = next(row for row in bundle["ledgerSnapshot"]["negotiations"] if row[0] == "neg-2")
        neighbor[5] = 100000
        result = archive.replay_local_evidence_bundle_bytes(self.changed_bytes(bundle))
        self.assertFalse(result["valid"])
        self.assertIn("offline evidence rejected", " ".join(result["errors"]))

    def test_unrehashed_change_and_external_digest_mismatch_are_detected(self):
        bundle = json.loads(self.export(self.fixture.build()))
        original_digest = bundle["bundleJcsSha256"]
        bundle["auditNowServerNs"] += 1
        self.assertIn("bundle JCS digest mismatch", " ".join(
            archive.replay_local_evidence_bundle_bytes(canonicalize(bundle))["errors"]))
        result = archive.replay_local_evidence_bundle_bytes(self.changed_bytes(bundle), original_digest)
        self.assertFalse(result["valid"])
        self.assertIn("external bundle digest mismatch", " ".join(result["errors"]))

    def test_wire_hash_missing_and_unreferenced_wire_controls(self):
        original = json.loads(self.export(self.fixture.build()))
        cases = []
        changed = copy.deepcopy(original)
        key = changed["planWireSha256"]
        changed["wires"][key] = base64.b64encode(b"different").decode()
        cases.append(changed)
        changed = copy.deepcopy(original)
        del changed["wires"][changed["traceWireSha256"]]
        cases.append(changed)
        changed = copy.deepcopy(original)
        changed["wires"][hashlib.sha256(b"unused").hexdigest()] = base64.b64encode(b"unused").decode()
        cases.append(changed)
        for changed in cases:
            with self.subTest(wires=len(changed["wires"])):
                result = archive.replay_local_evidence_bundle_bytes(self.changed_bytes(changed))
                self.assertFalse(result["valid"])
                self.assertFalse(result["offlineReplayVerified"])

    def test_closed_schema_rejects_sql_fields_bad_rows_and_false_qualification(self):
        original = json.loads(self.export(self.fixture.build()))
        changes = [("sql", "DROP TABLE audit"), ("fullProtocolQualified", True),
                   ("status", "QUALIFIED")]
        for field, value in changes:
            changed = copy.deepcopy(original)
            changed[field] = value
            self.assertFalse(archive.replay_local_evidence_bundle_bytes(self.changed_bytes(changed))["valid"])
        changed = copy.deepcopy(original)
        changed["ledgerSnapshot"]["negotiations"][0].append("extra-column")
        self.assertFalse(archive.replay_local_evidence_bundle_bytes(self.changed_bytes(changed))["valid"])

    def test_safe_integer_and_strict_observation_controls(self):
        original = json.loads(self.export(self.fixture.build()))
        for value in (True, -1, 9007199254740992, 1000000000.0):
            changed = copy.deepcopy(original)
            changed["auditNowServerNs"] = value
            result = archive.replay_local_evidence_bundle_bytes(encode(changed))
            self.assertFalse(result["valid"])
        changed = copy.deepcopy(original)
        changed["phases"][0]["requestSends"][0]["dropped"] = 1
        self.assertFalse(archive.replay_local_evidence_bundle_bytes(self.changed_bytes(changed))["valid"])

    def test_duplicate_keys_noncanonical_bytes_and_size_limit_rejected(self):
        raw = self.export(self.fixture.build())
        bundle = json.loads(raw)
        duplicated = b'{"status":"SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED",' + raw[1:]
        for changed in (duplicated, json.dumps(bundle, indent=2).encode(),
                        b" " * (archive.MAX_BUNDLE_BYTES + 1)):
            self.assertFalse(archive.replay_local_evidence_bundle_bytes(changed)["valid"])

    def test_code_schema_and_manifest_drift_rejected(self):
        original = json.loads(self.export(self.fixture.build()))
        for field in ("pins", "manifest"):
            changed = copy.deepcopy(original)
            if field == "pins":
                changed["auditorPins"]["resource_ledger.py"] = "0" * 64
            else:
                changed["expectedManifestJcsSha256"] = "0" * 64
            self.assertFalse(archive.replay_local_evidence_bundle_bytes(self.changed_bytes(changed))["valid"])

    def test_active_source_transaction_is_preserved(self):
        data = self.fixture.build()
        data[0].db.execute("BEGIN IMMEDIATE")
        with self.assertRaisesRegex(ValueError, "committed ResourceLedger"):
            self.export(data)
        self.assertTrue(data[0].db.in_transaction)
        data[0].db.rollback()

    def test_export_uses_captured_rows_not_source_after_capture(self):
        data = self.fixture.build()
        original = archive._capture

        def modify_after_capture(ledger):
            captured = original(ledger)
            ledger.db.execute("DELETE FROM audit WHERE event='COMMIT_APPLIED'")
            return captured

        with patch.object(archive, "_capture", side_effect=modify_after_capture):
            raw = self.export(data)
        self.assertTrue(archive.replay_local_evidence_bundle_bytes(raw)["valid"])
        self.assertFalse(self.fixture.audit(data)["valid"])


if __name__ == "__main__":
    unittest.main()
