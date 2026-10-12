"""Independent JS archive subset parity; deliberately not full ledger parity."""

import base64
import copy
import hashlib
import json
import shutil
import subprocess
import unittest
from unittest.mock import patch

import local_evidence_bundle_v1 as archive
from jcs_integer_profile import canonicalize
from negotiation_message import compute_response_digest
from tests import test_local_evidence_bundle_v1 as archive_fixtures
from tests import test_known_terminal_ledger_binding as ledger_fixtures
from tests.test_negotiation_message_pair import encode


NODE = shutil.which("node")
CHECKER = archive.ROOT / "local_evidence_bundle_node_v1.js"


@unittest.skipUnless(NODE, "Node.js is unavailable; no cross-runtime result")
class NodeLocalEvidenceBundleTests(unittest.TestCase):
    def setUp(self):
        self.fixture = archive_fixtures.LocalEvidenceBundleTests(methodName="runTest")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def node(self, raw, digest=None):
        command = [NODE, str(CHECKER)] + ([digest] if digest is not None else [])
        process = subprocess.run(command, input=raw, capture_output=True,
                                 cwd=archive.ROOT, timeout=30)
        result = json.loads(process.stdout)
        self.assertEqual(0 if result["valid"] else 1, process.returncode, process.stderr.decode())
        return result

    def changed_bytes(self, bundle):
        bundle["bundleJcsSha256"] = archive._bundle_digest(bundle)
        return canonicalize(bundle)

    def assert_both_reject(self, raw):
        self.assertFalse(self.node(raw)["valid"])
        self.assertFalse(archive.replay_local_evidence_bundle_bytes(raw)["valid"])

    def build(self, reject=False):
        return self.fixture.fixture.build(reject)

    def test_committed_and_rejected_manifest_digests_match(self):
        for reject in (False, True):
            with self.subTest(reject=reject):
                raw = self.fixture.export(self.build(reject))
                digest = json.loads(raw)["bundleJcsSha256"]
                py = archive.replay_local_evidence_bundle_bytes(raw, digest)
                node = self.node(raw, digest)
                self.assertTrue(py["valid"], py["errors"])
                self.assertTrue(node["valid"], node["errors"])
                self.assertEqual(py["jointAudit"]["manifestJcsSha256"], node["manifestJcsSha256"])
                self.assertTrue(node["externalBundleDigestMatched"])
                for name in ("archiveSourceAuthenticated", "signatureVerified", "protocolTimingReplayed",
                             "wireMessageSchemaValidated", "ledgerGlobalInvariantsReplayed",
                             "resourceEventOrderReplayed", "finiteLossBoundsReplayed",
                             "resourceEffectsIndependentlyVerified", "futureLossBoundQualified",
                             "fullPythonAuditEquivalent", "hostEvidenceQualified", "fullProtocolQualified"):
                    self.assertFalse(node[name], name)

    def test_persisted_retry_and_response_loss_preserve_manifest(self):
        data = self.build()
        self.fixture.fixture.extra_attempt(data, persist=True)
        raw = self.fixture.export(data)
        result = self.node(raw)
        self.assertTrue(result["valid"], result["errors"])
        self.assertEqual(json.loads(raw)["expectedManifestJcsSha256"], result["manifestJcsSha256"])

    def test_unicode_negotiation_identity_roundtrips(self):
        original = ledger_fixtures.transcript

        def unicode_transcript(reject):
            for request_raw, response_raw in original(reject):
                request, response = json.loads(request_raw), json.loads(response_raw)
                request["negotiationId"] = response["negotiationId"] = "neg-中文-\U00010000-\ue000"
                yield encode(request), encode(response)

        with patch.object(ledger_fixtures, "transcript", side_effect=unicode_transcript):
            data = self.build()
        for index, (request_raw, response_raw) in enumerate(data[2]):
            response = json.loads(response_raw)
            response["requestPayloadSha256"] = hashlib.sha256(canonicalize(json.loads(request_raw))).hexdigest()
            data[2][index] = (request_raw, encode(response))
            data[5][index] = [(request_raw, [encode(response)])]
        raw = self.fixture.export(data)
        node = self.node(raw)
        self.assertTrue(node["valid"], node["errors"])
        self.assertTrue(archive.replay_local_evidence_bundle_bytes(raw)["valid"])

    def test_independent_utf16_jcs_sorting_and_scalar_encoding(self):
        vector = {"\U00010000": 1, "\ue000": 2, "a": "中文/\n\U0001f642\u2028",
                  "__proto__": [0, 9007199254740991, True, None]}
        code = "const m=require(%s); const fs=require('node:fs'); process.stdout.write(m.canonicalize(m.parseUniqueIntegerJson(fs.readFileSync(0))).toString('base64'));" % json.dumps(str(CHECKER))
        process = subprocess.run([NODE, "-e", code], input=encode(vector),
                                 capture_output=True, timeout=30)
        self.assertEqual(0, process.returncode, process.stderr.decode())
        self.assertEqual(canonicalize(vector), base64.b64decode(process.stdout))

    def test_closed_schema_and_safe_integer_rejections_match(self):
        original = json.loads(self.fixture.export(self.build()))
        candidates = []
        for field, value in (("sql", "DROP TABLE audit"), ("fullProtocolQualified", True),
                             ("auditNowServerNs", True), ("auditNowServerNs", -1)):
            changed = copy.deepcopy(original)
            changed[field] = value
            candidates.append(self.changed_bytes(changed))
        changed = copy.deepcopy(original)
        changed["phases"][0]["requestSends"][0]["dropped"] = 1
        candidates.append(self.changed_bytes(changed))
        changed = copy.deepcopy(original)
        changed["ledgerSnapshot"]["negotiations"][0].append("extra-column")
        candidates.append(self.changed_bytes(changed))
        for raw in candidates:
            self.assert_both_reject(raw)

    def test_parser_duplicate_number_spelling_utf8_and_surrogate_controls(self):
        raw = self.fixture.export(self.build())
        text = raw.decode()
        fractional = text.replace('"auditNowServerNs":1000000000', '"auditNowServerNs":1000000000.0')
        unsafe = text.replace('"auditNowServerNs":1000000000', '"auditNowServerNs":9007199254740993')
        self.assertNotEqual(text, fractional)
        for changed in (b'{"status":"SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED",' + raw[1:],
                        fractional.encode(), unsafe.encode(), b"\xff", b'{"x":"\\ud800"}',
                        b" " + raw):
            self.assert_both_reject(changed)

    def test_wire_hash_pin_and_reference_rejections_match(self):
        original = json.loads(self.fixture.export(self.build()))
        cases = []
        changed = copy.deepcopy(original)
        changed["wires"][changed["planWireSha256"]] = base64.b64encode(b"different").decode()
        cases.append(changed)
        changed = copy.deepcopy(original)
        del changed["wires"][changed["traceWireSha256"]]
        cases.append(changed)
        changed = copy.deepcopy(original)
        changed["auditorPins"]["local-evidence-bundle-v1.schema.json"] = "0" * 64
        cases.append(changed)
        changed = copy.deepcopy(original)
        changed["expectedManifestJcsSha256"] = "0" * 64
        cases.append(changed)
        for changed in cases:
            self.assert_both_reject(self.changed_bytes(changed))

    def test_missing_arrived_row_rejected_independently(self):
        data = self.build()
        self.fixture.fixture.extra_attempt(data, persist=True)
        bundle = json.loads(self.fixture.export(data))
        bundle["ledgerSnapshot"]["request_attempts"] = [row for row in
            bundle["ledgerSnapshot"]["request_attempts"] if row[3] != 2]
        self.assert_both_reject(self.changed_bytes(bundle))

    def test_nonselected_business_response_change_rejected_independently(self):
        data = self.build(True)
        self.fixture.fixture.extra_attempt(data, persist=True)
        bundle = json.loads(self.fixture.export(data))
        entry = bundle["phases"][0]["arrivals"][-1]
        old = entry["responseWireSha256"]
        response = json.loads(base64.b64decode(bundle["wires"][old]))
        response["body"]["reason"] = "RESOURCE_EPOCH_CHANGED"
        response["body"]["decisionDigest"] = compute_response_digest(response)
        response_raw = encode(response)
        new = hashlib.sha256(response_raw).hexdigest()
        entry["responseWireSha256"] = new
        bundle["wires"][new] = base64.b64encode(response_raw).decode()
        del bundle["wires"][old]
        self.assert_both_reject(self.changed_bytes(bundle))

    def test_external_digest_mismatch_rejected_in_both(self):
        raw = self.fixture.export(self.build())
        self.assertFalse(self.node(raw, "0" * 64)["valid"])
        self.assertFalse(archive.replay_local_evidence_bundle_bytes(raw, "0" * 64)["valid"])

    def test_subset_acceptance_does_not_claim_resource_event_order_parity(self):
        raw = self.fixture.export(self.build())
        original_result = archive.replay_local_evidence_bundle_bytes(raw)
        bundle = json.loads(raw)
        events = bundle["ledgerSnapshot"]["audit"]
        next(row for row in events if row[2] == "COMMIT_APPLIED")[1] = 999999999
        # Coordinated self-rehash is possible without a trusted external pin.
        # Node checks the supplied projection hash, not the Python event theorem.
        neg_id = original_result["jointAudit"]["manifest"]["negotiationId"]
        snapshot = bundle["ledgerSnapshot"]
        projection = {"metadata": snapshot["metadata"][0],
                      "negotiation": next(row for row in snapshot["negotiations"] if row[0] == neg_id),
                      "attempts": sorted([[row[2], row[3], row[1], row[4], row[5], row[6]]
                                          for row in snapshot["request_attempts"] if row[0] == neg_id]),
                      "audit": [[row[0], row[1], row[2], row[4]]
                                for row in sorted(events) if row[3] == neg_id]}
        manifest = original_result["jointAudit"]["manifest"]
        manifest["snapshotProjectionJcsSha256"] = hashlib.sha256(canonicalize(projection)).hexdigest()
        bundle["expectedManifestJcsSha256"] = hashlib.sha256(canonicalize(manifest)).hexdigest()
        changed = self.changed_bytes(bundle)
        node = self.node(changed)
        self.assertTrue(node["valid"], node["errors"])
        self.assertFalse(node["ledgerGlobalInvariantsReplayed"])
        self.assertFalse(node["resourceEventOrderReplayed"])
        self.assertFalse(node["fullPythonAuditEquivalent"])
        self.assertFalse(archive.replay_local_evidence_bundle_bytes(changed)["valid"])


if __name__ == "__main__":
    unittest.main()
