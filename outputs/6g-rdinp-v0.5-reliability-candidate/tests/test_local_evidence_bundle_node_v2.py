"""Independent resource co-record audit; not full protocol equivalence."""

import base64
import copy
import hashlib
import json
import shutil
import subprocess
import unittest

import local_evidence_bundle_v1 as archive
from jcs_integer_profile import canonicalize
from tests import test_local_evidence_bundle_v1 as fixtures

NODE = shutil.which("node")


@unittest.skipUnless(NODE, "Node unavailable; no cross-runtime qualification")
class NodeResourceBundleTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.LocalEvidenceBundleTests(methodName="runTest")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def build(self, reject=False):
        return self.fixture.fixture.build(reject)

    def node(self, raw, version=2):
        process = subprocess.run([NODE, str(archive.ROOT / (
            "local_evidence_bundle_node_v%d.js" % version))], input=raw,
            capture_output=True, cwd=archive.ROOT, timeout=30)
        result = json.loads(process.stdout)
        self.assertEqual(0 if result["valid"] else 1, process.returncode,
                         process.stderr.decode())
        return result

    def rebind(self, bundle):
        """Coordinated self-rehash, not a trusted-source signature."""
        request = json.loads(base64.b64decode(bundle["wires"][
            bundle["phases"][0]["selectedRequestWireSha256"]]))
        neg_id = request["negotiationId"]
        snapshot = bundle["ledgerSnapshot"]
        projection = {"metadata": snapshot["metadata"][0],
            "negotiation": next(row for row in snapshot["negotiations"] if row[0] == neg_id),
            "attempts": sorted([[row[2], row[3], row[1], row[4], row[5], row[6]]
                for row in snapshot["request_attempts"] if row[0] == neg_id]),
            "audit": [[row[0], row[1], row[2], row[4]]
                for row in sorted(snapshot["audit"]) if row[3] == neg_id]}
        manifest = {"contract": "RDINP-LOCAL-EVIDENCE-JOIN-V1-CANDIDATE",
            "planWireSha256": bundle["planWireSha256"],
            "traceWireSha256": bundle["traceWireSha256"], "negotiationId": neg_id,
            "auditNowServerNs": bundle["auditNowServerNs"],
            "snapshotProjectionJcsSha256": hashlib.sha256(canonicalize(projection)).hexdigest(),
            "phases": []}
        for phase in bundle["phases"]:
            selected = json.loads(base64.b64decode(bundle["wires"][phase["selectedRequestWireSha256"]]))
            manifest["phases"].append(dict(phase, phaseId=selected["phaseId"]))
        bundle["expectedManifestJcsSha256"] = hashlib.sha256(canonicalize(manifest)).hexdigest()
        bundle["bundleJcsSha256"] = archive._bundle_digest(bundle)
        return canonicalize(bundle)

    def assert_parity(self, raw, valid):
        node = self.node(raw)
        py = archive.replay_local_evidence_bundle_bytes(raw)
        self.assertEqual(valid, node["valid"], node["errors"])
        self.assertEqual(valid, py["valid"], py["errors"])
        return node, py

    def neighbor(self, data, fresh_epoch=True):
        request = json.loads(data[2][0][0])
        request.update({"negotiationId": "neg-2", "intentId": "intent-2",
            "requestId": "neighbor-request", "operationId": "neighbor-operation",
            "messageId": "00000000-0000-4000-8000-000000000088"})
        request["signature"]["nonce"] = "synthetic-neighbor"
        if fresh_epoch:
            request["body"]["observedResourceEpoch"] = data[0].snapshot()["resourceEpoch"]
        response = data[0].handle_intent(request, "agent-c")
        return request, response

    def test_known_terminals_resource_scope_and_manifest_parity(self):
        for reject in (False, True):
            raw = self.fixture.export(self.build(reject))
            node, py = self.assert_parity(raw, True)
            self.assertEqual(py["jointAudit"]["manifestJcsSha256"], node["manifestJcsSha256"])
            for flag in ("resourceCoreReplayed", "ledgerGlobalInvariantsReplayed", "resourceEventOrderReplayed"):
                self.assertTrue(node[flag], flag)
            for flag in ("fullPythonAuditEquivalent", "wireMessageSchemaValidated", "protocolTimingReplayed",
                         "finiteLossBoundsReplayed", "signatureVerified", "archiveSourceAuthenticated",
                         "resourceEffectsIndependentlyVerified", "serverClockQualified",
                         "traceToServerTimeBridgeVerified", "eventTimestampIsEffectLinearization",
                         "futureLossBoundQualified", "hostEvidenceQualified", "fullProtocolQualified"):
                self.assertFalse(node[flag], flag)

    def test_prior_event_timestamp_scope_gap_is_closed(self):
        bundle = json.loads(self.fixture.export(self.build()))
        next(row for row in bundle["ledgerSnapshot"]["audit"] if row[2] == "COMMIT_APPLIED")[1] = 999999999
        raw = self.rebind(bundle)
        self.assertTrue(self.node(raw, 1)["valid"])
        self.assert_parity(raw, False)

    def test_persisted_retry_and_response_loss_remain_consistent(self):
        data = self.build()
        self.fixture.fixture.extra_attempt(data, persist=True)
        node, py = self.assert_parity(self.fixture.export(data), True)
        self.assertEqual(py["jointAudit"]["manifestJcsSha256"], node["manifestJcsSha256"])

    def test_observed_loss_bound_failure_does_not_upgrade_qualification(self):
        data = self.build()
        data[3][0] *= 4
        data[4][0] *= 4
        data[5][0] *= 4
        data[6][0] = [True, True, True, False]
        data[1]["phases"][0]["requestAttemptsSent"] = 4
        node, py = self.assert_parity(self.fixture.export(data), True)
        self.assertFalse(py["jointAudit"]["responseLossBoundsHeldInGivenTrace"])
        self.assertFalse(node["finiteLossBoundsReplayed"])
        self.assertFalse(node["futureLossBoundQualified"])
        self.assertFalse(node["fullProtocolQualified"])

    def test_event_sequence_missing_and_details_controls(self):
        original = json.loads(self.fixture.export(self.build()))
        for change in ("swap", "missing", "details", "extra"):
            bundle = copy.deepcopy(original)
            events = bundle["ledgerSnapshot"]["audit"]
            reserve = next(row for row in events if row[2] == "RESERVATION_CREATED")
            commit = next(row for row in events if row[2] == "COMMIT_APPLIED")
            if change == "swap":
                reserve[0], commit[0] = commit[0], reserve[0]
            elif change == "missing":
                events.remove(commit)
            elif change == "details":
                commit[4] = '{"reservationId":"wrong","fencingToken":1}'
            else:
                events.append([max(row[0] for row in events) + 1, commit[1],
                               "RESERVATION_EXPIRED", commit[3], "{}"])
            with self.subTest(change=change):
                self.assert_parity(self.rebind(bundle), False)

    def test_equal_effect_timestamps_are_allowed(self):
        bundle = json.loads(self.fixture.export(self.build()))
        reserve = next(row for row in bundle["ledgerSnapshot"]["audit"] if row[2] == "RESERVATION_CREATED")
        next(row for row in bundle["ledgerSnapshot"]["audit"] if row[2] == "COMMIT_APPLIED")[1] = reserve[1]
        self.assert_parity(self.rebind(bundle), True)

    def test_true_reserved_neighbor_pool_boundary_and_overcommit(self):
        data = self.build()
        _, response = self.neighbor(data)
        self.assertEqual("RESOURCE_OFFER", response["status"])
        original = json.loads(self.fixture.export(data))
        node, _ = self.assert_parity(canonicalize(original), True)
        self.assertEqual({"cpuMilli": 1000, "bandwidthKbps": 2000}, node["resourceSummary"]["used"])
        for column in (5, 6):
            bundle = copy.deepcopy(original)
            next(row for row in bundle["ledgerSnapshot"]["negotiations"] if row[0] == "neg-2")[column] += 1
            raw = self.rebind(bundle)
            self.assertTrue(self.node(raw, 1)["valid"])
            self.assert_parity(raw, False)

    def test_historical_neighbor_is_reserved_without_epoch_change(self):
        data = self.build()
        _, response = self.neighbor(data, fresh_epoch=False)
        self.assertEqual("RESOURCE_OFFER", response["status"])
        self.assertEqual("RESOURCE_RESERVED", response["reason"])
        bundle = json.loads(self.fixture.export(data))
        neighbor = next(row for row in bundle["ledgerSnapshot"]["negotiations"] if row[0] == "neg-2")
        self.assertEqual("RESERVED", neighbor[4])
        self.assertEqual(500, neighbor[5])
        neighbor[5] = 100000
        node, py = self.assert_parity(self.rebind(bundle), False)
        self.assertIn("active allocations exceed physical pool", " ".join(node["errors"]))
        self.assertIn("active allocations exceed protected physical pool", " ".join(py["errors"]))

    def test_stale_epoch_rejection_cannot_carry_resources(self):
        data = self.build()
        request = json.loads(data[2][0][0])
        request.update({"negotiationId": "neg-stale", "intentId": "intent-stale",
            "requestId": "stale-request", "operationId": "stale-operation",
            "messageId": "00000000-0000-4000-8000-000000000090"})
        request["signature"]["nonce"] = "synthetic-stale"
        # Positive but unequal to the current epoch; do not change the source.
        request["body"]["observedResourceEpoch"] = data[0].snapshot()["resourceEpoch"] + 1
        response = data[0].handle_intent(request, "agent-c")
        self.assertEqual("RESOURCE_EPOCH_CHANGED", response["reason"])
        bundle = json.loads(self.fixture.export(data))
        next(row for row in bundle["ledgerSnapshot"]["negotiations"] if row[0] == "neg-stale")[5] = 1
        node, py = self.assert_parity(self.rebind(bundle), False)
        self.assertIn("rejected negotiation changed resources", " ".join(node["errors"]))
        self.assertIn("rejected negotiation changed resources", " ".join(py["errors"]))

    def test_admission_shrink_does_not_cancel_existing_allocations(self):
        bundle = json.loads(self.fixture.export(self.build()))
        meta = bundle["ledgerSnapshot"]["metadata"][0]
        meta[3], meta[4] = 1, 1
        self.assert_parity(self.rebind(bundle), True)
        meta[3] = meta[1] + 1
        self.assert_parity(self.rebind(bundle), False)

    def test_reserved_release_deadline_strict_boundary(self):
        data = self.build()
        self.neighbor(data)
        bundle = json.loads(self.fixture.export(data))
        peer = next(row for row in bundle["ledgerSnapshot"]["negotiations"] if row[0] == "neg-2")
        plan = json.loads(base64.b64decode(bundle["wires"][bundle["planWireSha256"]]))
        bundle["auditNowServerNs"] = peer[10] + plan["resourceReleaseBudgetMs"] * 1000000
        self.assert_parity(self.rebind(bundle), True)
        bundle["auditNowServerNs"] += 1
        self.assert_parity(self.rebind(bundle), False)

    def test_expired_neighbor_without_receipt_is_not_active_allocation(self):
        data = self.build()
        self.neighbor(data)
        bundle = json.loads(self.fixture.export(data))
        peer = next(row for row in bundle["ledgerSnapshot"]["negotiations"] if row[0] == "neg-2")
        peer[4], peer[5] = "EXPIRED", 1000
        node, _ = self.assert_parity(self.rebind(bundle), True)
        self.assertEqual(500, node["resourceSummary"]["used"]["cpuMilli"])

    def test_incomplete_or_corrupt_selected_receipt_rejected(self):
        original = json.loads(self.fixture.export(self.build()))
        for column, value in ((12, None), (13, None), (16, None), (12, "0" * 64),
                              (15, "0" * 64), (16, "{}")):
            bundle = copy.deepcopy(original)
            bundle["ledgerSnapshot"]["negotiations"][0][column] = value
            with self.subTest(column=column, value=value):
                self.assert_parity(self.rebind(bundle), False)

    def test_duplicate_neighbor_effect_rejected(self):
        data = self.build()
        self.neighbor(data)
        bundle = json.loads(self.fixture.export(data))
        events = bundle["ledgerSnapshot"]["audit"]
        duplicate = copy.deepcopy(next(row for row in events if row[3] == "neg-2" and row[2] == "RESERVATION_CREATED"))
        duplicate[0] = max(row[0] for row in events) + 1
        events.append(duplicate)
        raw = self.rebind(bundle)
        self.assertTrue(self.node(raw, 1)["valid"])
        self.assert_parity(raw, False)

    def test_exact_bigint_total_rejects_sum_above_safe_integer_pool(self):
        data = self.build()
        self.neighbor(data)
        bundle = json.loads(self.fixture.export(data))
        meta = bundle["ledgerSnapshot"]["metadata"][0]
        meta[1] = 9007199254740991
        next(row for row in bundle["ledgerSnapshot"]["negotiations"] if row[0] == "neg-2")[5] = meta[1]
        self.assert_parity(self.rebind(bundle), False)

    def test_expired_neighbor_nonapplication_receipt_is_checked(self):
        data = self.build()
        request, offer = self.neighbor(data)
        ledger = data[0]
        lease = ledger.db.execute("SELECT lease_until_ns FROM negotiations WHERE neg_id='neg-2'").fetchone()[0]
        ledger.clock = lambda: lease + 1
        ledger.expire_due()
        commit = json.loads(data[2][2][0])
        for key in ("negotiationId", "intentId"):
            commit[key] = request[key]
        commit.update({"requestId": "neighbor-commit", "operationId": "neighbor-commit-operation",
                       "messageId": "00000000-0000-4000-8000-000000000089"})
        commit["signature"]["nonce"] = "synthetic-neighbor-commit"
        commit["body"] = {key: offer[key] for key in ("reservationId", "resourceEpoch", "fencingToken", "decisionDigest")}
        receipt = ledger.handle_commit(commit, "agent-c")
        self.assertEqual("COMMIT_NOT_APPLIED", receipt["status"])
        original = json.loads(self.fixture.export(data))
        node, _ = self.assert_parity(canonicalize(original), True)
        self.assertEqual(2, node["resourceSummary"]["durableReceiptCount"])
        for column, value in ((12, "0" * 64), (16, "{}"), (15, "0" * 64)):
            bundle = copy.deepcopy(original)
            next(row for row in bundle["ledgerSnapshot"]["negotiations"] if row[0] == "neg-2")[column] = value
            raw = self.rebind(bundle)
            self.assertTrue(self.node(raw, 1)["valid"])
            self.assert_parity(raw, False)


if __name__ == "__main__":
    unittest.main()
