"""One local signed conformance entry point, not a protocol qualification gate."""
import base64
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import unittest
from unittest.mock import patch

import cross_runtime_signed_evidence_v1 as joint
import local_evidence_bundle_v1 as archive
from jcs_integer_profile import canonicalize
from tests import test_signed_local_evidence_bundle_v1 as fixtures
from tests import test_signed_local_evidence_bundle_node_v1 as node_fixtures

NODE = shutil.which("node")
JWS, COSE = fixtures.FORMATS


@unittest.skipUnless(NODE, "No Node runtime; no joint conformance result")
class CrossRuntimeSignedEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.SignedLocalEvidenceBundleTests(methodName="runTest")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def audit(self, raw, keys, **kwargs):
        return joint.audit_cross_runtime_signed_evidence_bytes(raw, keys, **kwargs)

    def test_committed_rejected_ascii_unicode_and_both_formats_pass_without_qualification(self):
        for format in (JWS, COSE):
            for reject in (False, True):
                for unicode in (False, True):
                    raw, keys = self.fixture.build(format, reject=reject, unicode=unicode)
                    result = self.audit(raw, keys)
                    self.assertTrue(result["valid"], result["errors"])
                    self.assertTrue(result["crossRuntimeAgreementVerified"])
                    self.assertTrue(result["pythonOfflineReplayVerified"])
                    self.assertTrue(result["nodeLocalAuditVerified"])
                    self.assertEqual(4 if reject else 8, result["agreedEvidence"]["uniqueMessageWiresVerified"])
                    for field in joint.FALSE_GATES:
                        self.assertFalse(result[field], field)
                    self.assertFalse(result["fullInputFormalEquivalenceProof"])

    def test_bad_nonselected_signatures_after_rehash_reject_without_node_fallback(self):
        for format in (JWS, COSE):
            for kwargs, response in (({"dropped": True}, False), ({"extra_response": True}, True)):
                raw, keys = self.fixture.build(format, unicode=True, **kwargs)
                self.assertTrue(self.audit(raw, keys)["valid"])
                changed = self.fixture.change_nonselected_signature(raw, response=response)
                with patch.object(joint, "_run_node") as runner:
                    result = self.audit(changed, keys)
                self.assertFalse(result["valid"])
                self.assertFalse(result["crossRuntimeAgreementVerified"])
                runner.assert_not_called()

    def test_mixed_formats_exact_bindings_and_external_digest_inputs(self):
        raw, keys = self.fixture.build(JWS, unicode=True)
        bundle = json.loads(raw)
        old = bundle["phases"][0]["selectedResponseWireSha256"]
        response = json.loads(base64.b64decode(bundle["wires"][old]))
        changed = node_fixtures.NodeSignedLocalEvidenceTests.rewire(self, raw, {
            old: self.fixture.sign(response, COSE, "joint-mixed-response")})
        _, cose_keys = self.fixture.signer(COSE)
        supplied = json.loads(keys)
        supplied["bindings"].extend(item for item in json.loads(cose_keys)["bindings"] if item["role"] == "RESPONDER")
        keys = canonicalize(supplied)
        result = self.audit(changed, keys, expected_bundle_sha256=json.loads(changed)["bundleJcsSha256"],
                            expected_bindings_wire_sha256=hashlib.sha256(keys).hexdigest())
        self.assertTrue(result["valid"], result["errors"])
        self.assertEqual({JWS: 7, COSE: 1}, result["signatureFormatCounts"])
        for kw in ({"expected_bundle_sha256": "0" * 64}, {"expected_bindings_wire_sha256": "0" * 64}):
            self.assertFalse(self.audit(changed, keys, **kw)["valid"])

    def test_missing_node_does_not_upgrade_python_only_success(self):
        raw, keys = self.fixture.build(JWS)
        with patch.object(joint.shutil, "which", return_value=None):
            result = self.audit(raw, keys)
        self.assertTrue(result["pythonAudit"]["valid"])
        self.assertFalse(result["valid"])
        self.assertFalse(result["pythonOfflineReplayVerified"])
        self.assertIn("no Python-only fallback", ";".join(result["errors"]))

    def test_node_declared_invalid_missing_and_raised_top_or_nested_gates_reject(self):
        raw, keys = self.fixture.build(COSE)
        accepted = self.audit(raw, keys)
        self.assertTrue(accepted["valid"], accepted["errors"])
        original = accepted["nodeAudit"]
        controls = [dict(original, valid=False, errors=["negative independent audit"])]
        for field in joint.FALSE_GATES:
            controls.append(dict(original, **{field: True}))
        missing = copy.deepcopy(original)
        del missing["trustRootQualified"]
        controls.append(missing)
        nested = copy.deepcopy(original)
        nested["localAudit"]["hostEvidenceQualified"] = True
        controls.append(nested)
        for item in controls:
            with patch.object(joint, "_run_node", return_value=item):
                result = self.audit(raw, keys)
            self.assertFalse(result["valid"])
            self.assertFalse(result["crossRuntimeAgreementVerified"])
            self.assertFalse(result["safeToApplyResourceEffect"])

    def test_message_summary_manifest_format_count_and_loss_disagreements_reject(self):
        raw, keys = self.fixture.build(JWS)
        original = self.audit(raw, keys)["nodeAudit"]
        controls = []
        for field, value in (("bundleJcsSha256", "0" * 64), ("bindingsWireSha256", "0" * 64),
                             ("uniqueMessageWiresVerified", 7), ("messageSignatureChecks", []),
                             ("signatureVerified", False), ("signatureScope", "SELECTED_ONLY"),
                             ("offlineReplayVerified", True), ("fullPythonAuditEquivalent", True)):
            controls.append(dict(original, **{field: value}))
        changed = copy.deepcopy(original)
        changed["messageSignatureChecks"][0]["binding"]["publicKeySpkiDerSha256"] = "0" * 64
        controls.append(changed)
        changed = copy.deepcopy(original)
        changed["signatureFormatCounts"][JWS] = 7
        controls.append(changed)
        changed = copy.deepcopy(original)
        changed["localAudit"]["manifestJcsSha256"] = "0" * 64
        controls.append(changed)
        for field in ("requestLossBoundsHeldInGivenTrace", "responseLossBoundsHeldInGivenTrace"):
            changed = copy.deepcopy(original)
            changed["localAudit"]["protocolSummary"][field] = not changed["localAudit"]["protocolSummary"][field]
            controls.append(changed)
        for field in ("wireMessageSchemaValidated", "resourceCoreReplayed", "protocolTimingReplayed"):
            changed = copy.deepcopy(original)
            changed["localAudit"][field] = False
            controls.append(changed)
        for item in controls:
            with patch.object(joint, "_run_node", return_value=item):
                result = self.audit(raw, keys)
            self.assertFalse(result["valid"])
            self.assertFalse(result["crossRuntimeAgreementVerified"])

    def test_python_result_raised_gate_or_incomplete_replay_cannot_be_promoted(self):
        raw, keys = self.fixture.build(JWS)
        accepted = self.audit(raw, keys)
        self.assertTrue(accepted["valid"], accepted["errors"])
        original = accepted["pythonAudit"]
        controls = [dict(original, trustRootQualified=True), dict(original, offlineReplayVerified=False)]
        nested = copy.deepcopy(original)
        nested["localReplay"]["jointAudit"]["fullProtocolQualified"] = True
        controls.append(nested)
        for item in controls:
            with patch.object(joint.python_join, "audit_signed_local_evidence_bundle_bytes", return_value=item), \
                    patch.object(joint, "_run_node", return_value=accepted["nodeAudit"]):
                result = self.audit(raw, keys)
            self.assertFalse(result["valid"])
            self.assertFalse(result["crossRuntimeAgreementVerified"])

    def test_runtime_failure_timeout_bad_output_and_exit_mismatch_fail_closed(self):
        raw, keys = self.fixture.build(JWS)
        accepted = self.audit(raw, keys)
        self.assertTrue(accepted["valid"], accepted["errors"])
        good = canonicalize(accepted["nodeAudit"])
        controls = [(9, good), (1, good), (0, b'{"valid":false,"errors":[]}'),
                    (0, b'{"valid":true,"valid":true}'), (0, b"[]"), (0, b"\xff"),
                    (0, b"x" * (joint.MAX_NODE_OUTPUT_BYTES + 1))]
        for code, output in controls:
            completed = subprocess.CompletedProcess([], code, output, b"diagnostic")
            with patch.object(joint.subprocess, "run", return_value=completed):
                result = self.audit(raw, keys)
            self.assertFalse(result["valid"])
        for error in (OSError("local runtime error"), subprocess.TimeoutExpired("node", 30)):
            with patch.object(joint.subprocess, "run", side_effect=error):
                self.assertFalse(self.audit(raw, keys)["valid"])

    def test_byte_type_and_caps_reject_before_auditors_or_process(self):
        raw, keys = self.fixture.build(JWS)
        for index, values in ((0, (None, "text", b"x" * (joint.MAX_BUNDLE_BYTES + 1))),
                              (1, (None, "text", b"x" * (joint.MAX_BINDINGS_BYTES + 1)))):
            for value in values:
                args = [raw, keys]
                args[index] = value
                with patch.object(joint.python_join, "audit_signed_local_evidence_bundle_bytes") as py, \
                        patch.object(joint, "_run_node") as node:
                    self.assertFalse(self.audit(*args)["valid"])
                py.assert_not_called()
                node.assert_not_called()

    def test_five_dependency_pins_fail_closed_before_running_auditors(self):
        raw, keys = self.fixture.build(JWS)
        original_read = Path.read_bytes
        for name in joint.PINS:
            target = joint.ROOT / name
            def read(path):
                value = original_read(path)
                return value + b" " if path == target else value
            with patch.object(Path, "read_bytes", read), \
                    patch.object(joint.python_join, "audit_signed_local_evidence_bundle_bytes") as py, \
                    patch.object(joint, "_run_node") as node:
                result = self.audit(raw, keys)
            self.assertFalse(result["valid"])
            self.assertIn("unreviewed cross-runtime dependency bytes", ";".join(result["errors"]))
            py.assert_not_called()
            node.assert_not_called()

    def test_runner_rejects_open_duplicate_noncanonical_base64_and_oversize_input(self):
        original = {"bundleB64": "e30=", "bindingsB64": "e30=",
                    "expectedBundleJcsSha256": None, "expectedBindingsWireSha256": None}
        values = [canonicalize(dict(original, approved=True)),
                  b'{"bundleB64":"e30=",' + canonicalize(original)[1:],
                  canonicalize(dict(original, bundleB64="e30")), b"[]", b"\xff",
                  b"x" * (24 * 1024 * 1024 + 1)]
        for raw in values:
            process = subprocess.run([NODE, str(joint.ROOT / "signed_evidence_node_runner_v1.js")],
                input=raw, capture_output=True, timeout=30, cwd=joint.ROOT)
            self.assertEqual(1, process.returncode)
            result = json.loads(process.stdout)
            self.assertFalse(result["valid"])
            self.assertTrue(result["errors"])


if __name__ == "__main__":
    unittest.main()
