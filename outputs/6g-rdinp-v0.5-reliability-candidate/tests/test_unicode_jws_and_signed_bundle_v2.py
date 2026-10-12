"""Independent Unicode JWS and archive v2 controls; never trust/host evidence."""

import base64
import copy
import hashlib
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

import local_evidence_bundle_v1 as archive
import signed_local_evidence_bundle_v1 as old_join
import signed_local_evidence_bundle_v2 as new_join
import signed_http_request_v2 as ingress_v2
from jcs_integer_profile import canonicalize
from security.verify_jws_es256 import verify_es256_jws
from security.verify_jws_es256_v2 import verify_es256_jws_v2, MAX_MESSAGE_BYTES
from negotiation_message import VALIDATOR, audit_signed_http_request_bytes as old_ingress
from tests import test_signed_local_evidence_bundle_v1 as fixtures
from tests import test_local_evidence_bundle_node_v2 as rebind_fixture
from tests.test_negotiation_message_transcript import transcript
from tests.test_negotiation_message_pair import PLAN_RAW

NODE = shutil.which("node")
JWS, COSE = fixtures.FORMATS


@unittest.skipUnless(NODE, "Node unavailable; no cross-runtime Unicode result")
class UnicodeJwsAndSignedBundleTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.SignedLocalEvidenceBundleTests(methodName="runTest")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def key(self, format=JWS, role="INITIATOR"):
        _, raw = self.fixture.signer(format)
        return next(entry for entry in json.loads(raw)["bindings"] if entry["role"] == role)

    def checks(self, cases):
        module = str(archive.ROOT / "security" / "verify_jws_es256_node_v1.js")
        code = "const v=require(%s).verifyEs256Jws,p=JSON.parse(require('node:fs').readFileSync(0,'utf8'));process.stdout.write(JSON.stringify(p.map(x=>v(Buffer.from(x.raw,'base64'),x.pem,x.kid))));" % json.dumps(module)
        payload = [{"raw": base64.b64encode(raw).decode(), "pem": pem, "kid": kid} for raw, pem, kid in cases]
        process = subprocess.run([NODE, "-e", code], input=json.dumps(payload).encode(),
                                 capture_output=True, timeout=30, cwd=archive.ROOT)
        self.assertEqual(0, process.returncode, process.stderr.decode())
        node = json.loads(process.stdout)
        py = [verify_es256_jws_v2(raw, pem, kid) for raw, pem, kid in cases]
        self.assertEqual(py, node)
        return py

    def primitive(self, value="意图-😀", extension=None, nonce="Unicode-请求-😀"):
        message = json.loads(transcript()[0][0])
        message["intentId"] = value
        if extension is not None:
            # Deliberately primitive-only JSON/JCS coverage, not protocol Schema acceptance.
            message["diagnosticExtension"] = extension
        return self.fixture.sign(message, JWS, nonce)

    def pair_case(self, raw):
        key = self.key()
        return raw, key["publicKeySpkiPem"], key["kid"]

    def pretty_bundle(self, raw):
        bundle = json.loads(raw)
        mapping, wires = {}, {}
        for old, encoded in bundle["wires"].items():
            wire = base64.b64decode(encoded)
            if old not in (bundle["planWireSha256"], bundle["traceWireSha256"]):
                message = json.loads(wire)
                wire = json.dumps(dict(reversed(list(message.items()))), ensure_ascii=True, indent=2).encode()
            new = hashlib.sha256(wire).hexdigest()
            mapping[old] = new
            wires[new] = base64.b64encode(wire).decode()
        bundle["wires"] = wires
        for phase in bundle["phases"]:
            for field in ("selectedRequestWireSha256", "selectedResponseWireSha256"):
                phase[field] = mapping[phase[field]]
            for send in phase["requestSends"]:
                send["wireSha256"] = mapping[send["wireSha256"]]
            for arrival in phase["arrivals"]:
                for field in ("requestWireSha256", "responseWireSha256"):
                    arrival[field] = mapping[arrival[field]]
        return rebind_fixture.NodeResourceBundleTests.rebind(self, bundle)

    def test_unicode_scalar_and_utf16_key_order_vectors_match_independent_node(self):
        values = ["ASCII", "中文", "😀", "é", "e\u0301", "\U00010000", "\ue000", "\ufffd",
                  "a\u2028b\u2029c", "\0\b\t\n\f\r", "quote\"/\\", "\U0010ffff"]
        cases = [self.pair_case(self.primitive(value, {"\ue000": 1, "😀": 2, "\U00010000": 3,
                    "nested": [None, True, False, 0, 9007199254740991]})) for value in values]
        self.assertTrue(all(self.checks(cases)))

    def test_pretty_reordered_and_escaped_json_preserves_logical_signature(self):
        raw = self.primitive()
        message = json.loads(raw)
        variants = [raw, json.dumps(message, indent=2, ensure_ascii=False).encode(),
                    json.dumps(dict(reversed(list(message.items()))), ensure_ascii=True).encode(),
                    b"\n\t " + raw + b" \r\n"]
        self.assertTrue(all(self.checks([self.pair_case(value) for value in variants])))
        pem, kid = self.key()["publicKeySpkiPem"], self.key()["kid"]
        self.assertTrue(all(not verify_es256_jws(value, pem, kid) for value in variants))

    def test_unicode_kid_nonce_and_all_protocol_id_fields_match_without_ascii_restriction(self):
        message = json.loads(transcript()[0][0])
        for name in ("negotiationId", "intentId", "requestId", "operationId"):
            message[name] = "Unicode-标识-😀-" + name
        message["sender"]["agentId"] = "发起方-😀"
        message["recipient"]["agentId"] = "响应方-😀"
        kid, nonce = "测试密钥-😀", "本地请求-😀"
        module = str(archive.ROOT.parent / "6g-rdinp-v0.4-draft" / "security" / "rdinp_crypto.js")
        code = "const c=require('node:crypto'),m=require(%s),p=JSON.parse(require('node:fs').readFileSync(0,'utf8'));const k=c.generateKeyPairSync('ec',{namedCurve:'P-256'});delete p.message.signature;const signed={...p.message,signature:m.signEnvelope(p.message,{alg:'ES256',format:'JWS-COMPACT-DETACHED',kid:p.kid,nonce:p.nonce,scope:'RDINP-COMPOSITION-V0.5-CANDIDATE'},k.privateKey)};process.stdout.write(JSON.stringify({raw:m.jcsCanonicalize(signed).toString('base64'),pem:k.publicKey.export({type:'spki',format:'pem'})}));" % json.dumps(module)
        output = subprocess.check_output([NODE, "-e", code], input=json.dumps({"message": message,
            "kid": kid, "nonce": nonce}, ensure_ascii=True).encode(), timeout=15)
        generated = json.loads(output)
        raw = base64.b64decode(generated["raw"])
        self.assertTrue(VALIDATOR.is_valid(json.loads(raw)))
        self.assertEqual([True], self.checks([(raw, generated["pem"], kid)]))
        self.assertFalse(verify_es256_jws(raw, generated["pem"], kid))

    def test_unicode_http_ingress_all_phases_routes_and_asserted_identity_remain_bound(self):
        raw, bindings = self.fixture.build(JWS, unicode=True)
        bundle = json.loads(raw)
        key = self.key()
        for phase in bundle["phases"]:
            request_raw = base64.b64decode(bundle["wires"][phase["selectedRequestWireSha256"]])
            request = json.loads(request_raw)
            family = "intents" if request["messageType"] == "INTENT_REQUEST" else "commits"
            args = (PLAN_RAW, request_raw, family, request["negotiationId"], request["phaseId"],
                    "agent-c", "agent-s", key["kid"], key["publicKeySpkiPem"])
            result = ingress_v2.audit_signed_http_request_bytes(*args)
            self.assertTrue(result["valid"], result["errors"])
            self.assertTrue(result["signatureVerified"])
            self.assertTrue(result["callerIdentityMatched"])
            self.assertFalse(old_ingress(*args)["valid"])
            for flag in ("trustRootQualified", "senderKeyOwnershipAuthenticated", "keyValidityAndRevocationVerified",
                         "noncePersistenceVerified", "safeToApplyResourceEffect", "fullProtocolQualified"):
                self.assertFalse(result[flag], flag)
            changes = ((2, "commits" if family == "intents" else "intents"), (3, "wrong-neg"),
                       (4, "wrong-phase"), (5, "impostor"), (6, "wrong-recipient"), (7, "wrong-kid"),
                       (8, self.key(role="RESPONDER")["publicKeySpkiPem"]))
            for index, value in changes:
                changed = list(args)
                changed[index] = value
                self.assertFalse(ingress_v2.audit_signed_http_request_bytes(*changed)["valid"])

    def test_unicode_is_not_normalized_by_signature_reconstruction(self):
        raw = self.primitive("é")
        message = json.loads(raw)
        message["intentId"] = "e\u0301"
        self.assertEqual([True, False], self.checks([self.pair_case(raw), self.pair_case(canonicalize(message))]))

    def test_ingress_byte_guard_rejects_bad_types_deep_inputs_and_local_oversize(self):
        raw = self.primitive("ASCII")
        key = self.key()
        deep = b"[" * 1500 + b"0" + b"]" * 1500
        args = [PLAN_RAW, raw, "intents", "neg-1", "INTENT_INITIAL", "agent-c", "agent-s",
                key["kid"], key["publicKeySpkiPem"]]
        for index in (0, 1):
            for value in (None, "not bytes", b"\xff", deep, b" " * (MAX_MESSAGE_BYTES + 1)):
                changed = list(args)
                changed[index] = value
                result = ingress_v2.audit_signed_http_request_bytes(*changed)
                self.assertFalse(result["valid"])
                self.assertFalse(result["signatureVerified"])
                self.assertFalse(result["safeToApplyResourceEffect"])

    def test_malformed_byte_profile_inputs_fail_closed_even_if_json_parse_is_permissive(self):
        raw = self.primitive("ASCII", nonce="ascii-nonce")
        cases = [b'{"intentId":"ASCII",' + raw[1:],
                 raw.replace(b'"cpuMilli":500', b'"cpuMilli":500.0'),
                 raw.replace(b'"cpuMilli":500', b'"cpuMilli":5e2'),
                 raw.replace(b'"cpuMilli":500', b'"cpuMilli":NaN'),
                 raw.replace(b'"cpuMilli":500', b'"cpuMilli":9007199254740992'),
                 raw.replace(b'"intentId":"ASCII"', b'"intentId":"\\ud800"'),
                 raw.replace(b'"intentId":"ASCII"', b'"intentId":"\xff"'),
                 raw + b"{}", b"\xef\xbb\xbf" + raw, b"[]", b"null", b"{}", b" "]
        self.assertFalse(any(self.checks([self.pair_case(value) for value in cases])))

    def test_header_envelope_and_payload_coverage_controls_match(self):
        raw = self.primitive("ASCII", nonce="ascii-nonce")
        original = json.loads(raw)
        cases = []
        for field, value in (("nonce", "another"), ("kid", "another"), ("scope", "WRONG"),
                             ("canonicalization", "wrong"), ("alg", "Ed25519"), ("format", COSE)):
            changed = copy.deepcopy(original)
            changed["signature"][field] = value
            cases.append(canonicalize(changed))
        for field in ("sender", "recipient", "createdAt", "phasePlanSha256", "intentId", "body"):
            changed = copy.deepcopy(original)
            if field in ("sender", "recipient"):
                changed[field]["agentId"] += "-wrong"
            elif field == "body":
                changed[field]["requestedResources"]["cpuMilli"] += 1
            else:
                changed[field] += "x"
            cases.append(canonicalize(changed))
        header, _, tail = original["signature"]["value"].split(".")
        for value in (header + ".attached." + tail, header + "..AA", header + ".." + tail + "=",
                      header + ".." + tail + ".extra", "!.." + tail, ""):
            changed = copy.deepcopy(original)
            changed["signature"]["value"] = value
            cases.append(canonicalize(changed))
        self.assertFalse(any(self.checks([self.pair_case(value) for value in cases])))

    def test_wrong_keys_curves_and_caller_types_are_rejected(self):
        raw = self.primitive()
        key = self.key()
        wrong = ec.generate_private_key(ec.SECP384R1()).public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
        cases = [(raw, wrong, key["kid"]), (raw, "invalid PEM", key["kid"]),
                 (raw, self.key(role="RESPONDER")["publicKeySpkiPem"], key["kid"]),
                 (raw, key["publicKeySpkiPem"], "wrong-kid"),
                 (raw, None, key["kid"]), (raw, key["publicKeySpkiPem"], None)]
        self.assertFalse(any(self.checks(cases)))

    def test_local_size_and_depth_caps_are_not_protocol_qualification(self):
        raw = self.primitive()
        message = json.loads(raw)
        nested = None
        for _ in range(130):
            nested = [nested]
        message["diagnosticExtension"] = nested
        cases = [b" " * (MAX_MESSAGE_BYTES + 1), json.dumps(message).encode()]
        self.assertFalse(any(self.checks([self.pair_case(value) for value in cases])))

    def test_historical_signature_unused_pad_bit_alias_policy_is_not_silently_changed(self):
        raw = self.primitive("ASCII", nonce="ascii-nonce")
        message = json.loads(raw)
        header, _, signature = message["signature"]["value"].split(".")
        alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
        alias = signature[:-1] + alphabet[alphabet.index(signature[-1]) | 1]
        self.assertNotEqual(signature, alias)
        message["signature"]["value"] = header + ".." + alias
        changed = canonicalize(message)
        self.assertEqual([True, True], self.checks([self.pair_case(raw), self.pair_case(changed)]))
        key = self.key()
        self.assertTrue(verify_es256_jws(changed, key["publicKeySpkiPem"], key["kid"]))

    def test_full_unicode_committed_rejected_and_cose_archives_preserve_false_gates(self):
        for format in (JWS, COSE):
            for reject in (False, True):
                raw, keys = self.fixture.build(format, reject=reject, unicode=True)
                result = new_join.audit_signed_local_evidence_bundle_bytes(raw, keys)
                self.assertTrue(result["valid"], result["errors"])
                self.assertEqual(4 if reject else 8, result["uniqueMessageWiresVerified"])
                if format == JWS:
                    self.assertFalse(old_join.audit_signed_local_evidence_bundle_bytes(raw, keys)["valid"])
                for field in ("trustRootQualified", "senderKeyOwnershipAuthenticated", "keyValidityAndRevocationVerified",
                              "noncePersistenceVerified", "planTraceLedgerCryptographicallyAuthenticated",
                              "archiveSourceAuthenticated", "captureProvenanceVerified", "lossObservationProvenanceVerified",
                              "resourceEffectsIndependentlyVerified", "deadlineIndependentlyVerified",
                              "futureLossBoundQualified", "safeToApplyResourceEffect", "hostEvidenceQualified", "fullProtocolQualified"):
                    self.assertFalse(result[field], field)

    def test_whole_archive_json_spelling_variants_keep_logical_request_links(self):
        raw, keys = self.fixture.build(JWS, unicode=True)
        changed = self.pretty_bundle(raw)
        self.assertTrue(archive.replay_local_evidence_bundle_bytes(changed)["valid"])
        result = new_join.audit_signed_local_evidence_bundle_bytes(changed, keys)
        self.assertTrue(result["valid"], result["errors"])
        self.assertNotEqual(json.loads(raw)["bundleJcsSha256"], result["bundleJcsSha256"])
        self.assertFalse(result["archiveSourceAuthenticated"])

    def test_unicode_nonselected_signatures_remain_required_after_archive_rehash(self):
        for kwargs, response in (({"dropped": True}, False), ({"extra_response": True}, True)):
            raw, keys = self.fixture.build(JWS, unicode=True, **kwargs)
            self.assertTrue(new_join.audit_signed_local_evidence_bundle_bytes(raw, keys)["valid"])
            changed = self.fixture.change_nonselected_signature(raw, response=response)
            self.assertTrue(archive.replay_local_evidence_bundle_bytes(changed)["valid"])
            result = new_join.audit_signed_local_evidence_bundle_bytes(changed, keys)
            self.assertFalse(result["valid"])
            self.assertTrue(result["offlineReplayVerified"])
            self.assertFalse(result["messageSignaturesVerified"])

    def test_v2_caller_key_and_external_digest_controls_remain_fail_closed(self):
        raw, keys = self.fixture.build(JWS, unicode=True)
        original = json.loads(keys)
        changed = copy.deepcopy(original)
        changed["bindings"][0]["publicKeySpkiPem"] = changed["bindings"][1]["publicKeySpkiPem"]
        duplicate = copy.deepcopy(original)
        duplicate["bindings"].append(copy.deepcopy(duplicate["bindings"][0]))
        for value in (changed, duplicate, dict(original, approved=True), dict(original, status="APPROVED")):
            self.assertFalse(new_join.audit_signed_local_evidence_bundle_bytes(raw, canonicalize(value))["valid"])
        for kwargs in ({"expected_bundle_sha256": "0" * 64}, {"expected_bindings_wire_sha256": "0" * 64}):
            self.assertFalse(new_join.audit_signed_local_evidence_bundle_bytes(raw, keys, **kwargs)["valid"])
        accepted = new_join.audit_signed_local_evidence_bundle_bytes(raw, keys,
            json.loads(raw)["bundleJcsSha256"], hashlib.sha256(keys).hexdigest())
        self.assertTrue(accepted["valid"], accepted["errors"])

    def test_v2_pins_and_exact_schema_read_prevent_drift_without_mutating_v1(self):
        raw, keys = self.fixture.build(JWS, unicode=True)
        original_read = Path.read_bytes
        for name in new_join.PINS:
            target = archive.ROOT / name
            def read(path):
                value = original_read(path)
                return value + b" " if path == target else value
            with patch.object(Path, "read_bytes", read):
                self.assertFalse(new_join.audit_signed_local_evidence_bundle_bytes(raw, keys)["valid"])
        target = archive.ROOT / "local-message-key-bindings-v1.schema.json"
        reads = []
        def read_once(path):
            if path == target:
                reads.append(path)
                if len(reads) > 1:
                    return b"{}"
            return original_read(path)
        with patch.object(Path, "read_bytes", read_once):
            result = new_join.audit_signed_local_evidence_bundle_bytes(raw, keys)
        self.assertTrue(result["valid"], result["errors"])
        self.assertEqual(1, len(reads))


if __name__ == "__main__":
    unittest.main()
