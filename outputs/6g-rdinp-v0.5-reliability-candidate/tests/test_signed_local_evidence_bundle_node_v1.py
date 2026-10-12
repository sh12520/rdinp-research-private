"""Both-format independent Node signature joins; all evidence remains synthetic."""
import base64
import copy
import hashlib
import json
import shutil
import subprocess
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

import local_evidence_bundle_v1 as archive
import signed_local_evidence_bundle_v2 as python_join
from jcs_integer_profile import canonicalize
from security.verify_cose_es256 import Tag, cbor_encode, decode_strict, verify_es256_cose
from security.verify_jws_es256 import parse_strict
from tests import test_signed_local_evidence_bundle_v1 as fixtures
from tests import test_unicode_jws_and_signed_bundle_v2 as spelling
from tests import test_local_evidence_bundle_node_v2 as rebind_fixture
from tests.test_negotiation_message_transcript import transcript

NODE = shutil.which("node")
JWS, COSE = fixtures.FORMATS


@unittest.skipUnless(NODE, "Node unavailable; no signed archive interop evidence")
class NodeSignedLocalEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.SignedLocalEvidenceBundleTests(methodName="runTest")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def node(self, raw, keys, expected=None, expected_keys=None, hook=""):
        module = str(archive.ROOT / "signed_local_evidence_bundle_node_v1.js")
        code = "const fs=require('node:fs'),p=JSON.parse(fs.readFileSync(0,'utf8')),v=require(%s);%s;process.stdout.write(JSON.stringify(v.auditSignedBundle(Buffer.from(p.raw,'base64'),Buffer.from(p.keys,'base64'),p.expected,p.expectedKeys)));" % (json.dumps(module), hook)
        process = subprocess.run([NODE, "-e", code], input=json.dumps({
            "raw": base64.b64encode(raw).decode(), "keys": base64.b64encode(keys).decode(),
            "expected": expected, "expectedKeys": expected_keys}).encode(), capture_output=True,
            timeout=30, cwd=archive.ROOT)
        self.assertEqual(0, process.returncode, process.stderr.decode())
        return json.loads(process.stdout)

    def compare(self, raw, keys, want=True, **kwargs):
        node = self.node(raw, keys, **kwargs)
        py = python_join.audit_signed_local_evidence_bundle_bytes(raw, keys,
            kwargs.get("expected"), kwargs.get("expected_keys"))
        self.assertEqual(want, py["valid"], py["errors"])
        self.assertEqual(py["valid"], node["valid"], node["errors"])
        if want:
            self.assertEqual(py["messageSignatureChecks"], node["messageSignatureChecks"])
            self.assertEqual(py["bundleJcsSha256"], node["bundleJcsSha256"])
            self.assertEqual(py["bindingsWireSha256"], node["bindingsWireSha256"])
        return node

    def cose_checks(self, cases):
        module = str(archive.ROOT / "security" / "verify_cose_es256_node_v1.js")
        code = "const v=require(%s).verifyEs256Cose,p=JSON.parse(require('node:fs').readFileSync(0,'utf8'));process.stdout.write(JSON.stringify(p.map(x=>v(Buffer.from(x.raw,'base64'),x.pem,x.kid))));" % json.dumps(module)
        payload = [{"raw": base64.b64encode(raw).decode(), "pem": pem, "kid": kid} for raw, pem, kid in cases]
        process = subprocess.run([NODE, "-e", code], input=json.dumps(payload).encode(),
                                 capture_output=True, timeout=30, cwd=archive.ROOT)
        self.assertEqual(0, process.returncode, process.stderr.decode())
        node = json.loads(process.stdout)
        py = []
        for raw, pem, kid in cases:
            try:
                message = parse_strict(raw)
                canonicalize(message)
                py.append(verify_es256_cose(message, pem, kid))
            except (ValueError, TypeError, KeyError, AttributeError, UnicodeError):
                py.append(False)
        self.assertEqual(py, node)
        return node

    def primitive(self, value="意图-😀", nonce="本地-随机数-😀"):
        message = json.loads(transcript()[0][0])
        message["intentId"] = value
        return self.fixture.sign(message, COSE, nonce)

    def key(self):
        _, raw = self.fixture.signer(COSE)
        return next(item for item in json.loads(raw)["bindings"] if item["role"] == "INITIATOR")

    def cases(self, raws):
        key = self.key()
        return [(raw, key["publicKeySpkiPem"], key["kid"]) for raw in raws]

    def rewire(self, raw, replacements):
        bundle = json.loads(raw)
        mapping = {}
        for old, wire in replacements.items():
            new = hashlib.sha256(wire).hexdigest()
            mapping[old] = new
            del bundle["wires"][old]
            bundle["wires"][new] = base64.b64encode(wire).decode()
        for phase in bundle["phases"]:
            for field in ("selectedRequestWireSha256", "selectedResponseWireSha256"):
                phase[field] = mapping.get(phase[field], phase[field])
            for send in phase["requestSends"]:
                send["wireSha256"] = mapping.get(send["wireSha256"], send["wireSha256"])
            for arrival in phase["arrivals"]:
                for field in ("requestWireSha256", "responseWireSha256"):
                    arrival[field] = mapping.get(arrival[field], arrival[field])
        return rebind_fixture.NodeResourceBundleTests.rebind(self, bundle)

    def test_committed_and_rejected_both_formats_unicode_all_wire_summaries_match(self):
        for format in (JWS, COSE):
            for reject in (False, True):
                for unicode in (False, True):
                    raw, keys = self.fixture.build(format, reject=reject, unicode=unicode)
                    result = self.compare(raw, keys)
                    self.assertEqual(4 if reject else 8, result["uniqueMessageWiresVerified"])
                    self.assertEqual(result["uniqueMessageWiresVerified"], result["signatureFormatCounts"][format])
                    self.assertTrue(result["nodeLocalAuditVerified"])
                    self.assertFalse(result["offlineReplayVerified"])
                    self.assertFalse(result["fullPythonAuditEquivalent"])
                    self.assertFalse(result["localAudit"]["signatureVerified"])
                    for field in ("trustRootQualified", "senderKeyOwnershipAuthenticated", "noncePersistenceVerified",
                                  "keyValidityAndRevocationVerified", "archiveSourceAuthenticated", "captureProvenanceVerified",
                                  "planTraceLedgerCryptographicallyAuthenticated", "lossObservationProvenanceVerified",
                                  "resourceEffectsIndependentlyVerified", "deadlineIndependentlyVerified",
                                  "futureLossBoundQualified", "safeToApplyResourceEffect", "hostEvidenceQualified", "fullProtocolQualified"):
                        self.assertFalse(result[field], field)

    def test_dropped_requests_and_nonselected_generated_responses_must_verify(self):
        for format in (JWS, COSE):
            for kwargs, response, count in (({"dropped": True}, False, 9), ({"extra_response": True}, True, 10)):
                raw, keys = self.fixture.build(format, unicode=True, **kwargs)
                self.assertEqual(count, self.compare(raw, keys)["uniqueMessageWiresVerified"])
                changed = self.fixture.change_nonselected_signature(raw, response=response)
                self.assertTrue(archive.replay_local_evidence_bundle_bytes(changed)["valid"])
                result = self.compare(changed, keys, False)
                self.assertTrue(result["nodeLocalAuditVerified"])
                self.assertFalse(result["messageSignaturesVerified"])

    def test_mixed_format_response_archive_requires_exact_three_used_bindings(self):
        raw, keys = self.fixture.build(JWS, unicode=True)
        bundle = json.loads(raw)
        old = bundle["phases"][0]["selectedResponseWireSha256"]
        response = json.loads(base64.b64decode(bundle["wires"][old]))
        changed = self.rewire(raw, {old: self.fixture.sign(response, COSE, "mixed-response-nonce")})
        _, cose_keys = self.fixture.signer(COSE)
        supplied = json.loads(keys)
        supplied["bindings"].extend(item for item in json.loads(cose_keys)["bindings"] if item["role"] == "RESPONDER")
        result = self.compare(changed, canonicalize(supplied))
        self.assertEqual({JWS: 7, COSE: 1}, result["signatureFormatCounts"])
        self.compare(changed, keys, False)
        supplied["bindings"].extend(item for item in json.loads(cose_keys)["bindings"] if item["role"] == "INITIATOR")
        self.compare(changed, canonicalize(supplied), False)

    def test_json_wire_spelling_variants_preserve_crypto_but_change_wire_digest(self):
        for format in (JWS, COSE):
            raw, keys = self.fixture.build(format, unicode=True)
            changed = spelling.UnicodeJwsAndSignedBundleTests.pretty_bundle(self, raw)
            result = self.compare(changed, keys)
            self.assertNotEqual(json.loads(raw)["bundleJcsSha256"], result["bundleJcsSha256"])

    def test_exact_caller_binding_identity_keys_duplicates_and_unused_entries(self):
        raw, keys = self.fixture.build(JWS)
        original = json.loads(keys)
        controls = []
        for field, value in (("agentId", "wrong"), ("role", "RESPONDER"), ("kid", "wrong"),
                             ("alg", "Ed25519"), ("format", COSE)):
            item = copy.deepcopy(original)
            item["bindings"][0][field] = value
            controls.append(item)
        swapped = copy.deepcopy(original)
        swapped["bindings"][0]["publicKeySpkiPem"] = swapped["bindings"][1]["publicKeySpkiPem"]
        controls.append(swapped)
        duplicate = copy.deepcopy(original)
        duplicate["bindings"].append(copy.deepcopy(duplicate["bindings"][0]))
        controls.append(duplicate)
        extra = copy.deepcopy(original)
        extra["bindings"].append(dict(extra["bindings"][0], kid="unused"))
        controls.append(extra)
        controls.append(dict(original, bindings=original["bindings"][:1]))
        for value in controls:
            self.compare(raw, canonicalize(value), False)

    def test_closed_schema_all_fields_unicode_lengths_and_canonical_input(self):
        raw, keys = self.fixture.build(COSE)
        original = json.loads(keys)
        controls = [dict(original, approved=True), dict(original, status="APPROVED"),
                    dict(original, contract="wrong"), dict(original, bindings=[]),
                    dict(original, bindings=original["bindings"] * 9)]
        for field in original["bindings"][0]:
            value = copy.deepcopy(original)
            del value["bindings"][0][field]
            controls.append(value)
        for field, value in (("agentId", ""), ("kid", "😀" * 129), ("role", None),
                             ("publicKeySpkiPem", "x" * 4097), ("approved", True)):
            item = copy.deepcopy(original)
            item["bindings"][0][field] = value
            controls.append(item)
        for item in controls:
            self.compare(raw, canonicalize(item), False)
        for value in (json.dumps(original, indent=2).encode(), b'{"status":"UNTRUSTED_CALLER_INPUT",' + keys[1:],
                      keys + b"{}", b"\xff", b"\xef\xbb\xbf" + keys, b" " * (128 * 1024 + 1)):
            self.compare(raw, value, False)

    def test_public_key_only_contract_rejects_private_wrong_curve_and_nonascii(self):
        raw, keys = self.fixture.build(JWS)
        private = ec.generate_private_key(ec.SECP256R1())
        p384 = ec.generate_private_key(ec.SECP384R1())
        controls = [private.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                        serialization.NoEncryption()).decode(),
                    p384.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode(),
                    "invalid PEM", "公钥"]
        for pem in controls:
            item = json.loads(keys)
            item["bindings"][0]["publicKeySpkiPem"] = pem
            self.compare(raw, canonicalize(item), False)

    def test_external_digest_matches_do_not_authenticate_archive_or_keys(self):
        raw, keys = self.fixture.build(COSE)
        result = self.compare(raw, keys, expected=json.loads(raw)["bundleJcsSha256"],
                              expected_keys=hashlib.sha256(keys).hexdigest())
        self.assertTrue(result["externalBindingsWireDigestMatched"])
        self.assertFalse(result["archiveSourceAuthenticated"])
        self.compare(raw, keys, False, expected="0" * 64)
        self.compare(raw, keys, False, expected_keys="0" * 64)

    def test_node_local_structural_and_resource_gates_cannot_be_bypassed_by_valid_signatures(self):
        raw, keys = self.fixture.build(JWS)
        original = json.loads(raw)
        for field in ("bundleJcsSha256", "expectedManifestJcsSha256"):
            item = copy.deepcopy(original)
            item[field] = "0" * 64
            self.compare(canonicalize(item), keys, False)
        item = copy.deepcopy(original)
        item["ledgerSnapshot"]["metadata"][0][1] = 1
        changed = rebind_fixture.NodeResourceBundleTests.rebind(self, item)
        self.compare(changed, keys, False)

    def test_pins_fail_closed_and_binding_schema_is_read_once(self):
        raw, keys = self.fixture.build(JWS)
        module = str(archive.ROOT / "signed_local_evidence_bundle_node_v1.js")
        pins = json.loads(subprocess.check_output([NODE, "-e", "process.stdout.write(JSON.stringify(require(%s).PINS))" % json.dumps(module)]))
        for name in pins:
            hook = "const original=fs.readFileSync;fs.readFileSync=function(file,...args){const value=original(file,...args);return String(file).replaceAll('\\\\','/').endsWith(%s)?Buffer.concat([value,Buffer.from(' ')]):value;}" % json.dumps("/" + name)
            result = self.node(raw, keys, hook=hook)
            self.assertFalse(result["valid"], name)
            self.assertIn("unreviewed local dependency", ";".join(result["errors"]))
        hook = "let reads=0;const original=fs.readFileSync;fs.readFileSync=function(file,...args){if(String(file).endsWith('local-message-key-bindings-v1.schema.json')&&++reads>1)return Buffer.from('{}');return original(file,...args);};"
        self.assertTrue(self.node(raw, keys, hook=hook)["valid"])
        bad = dict(json.loads(keys), approved=True)
        self.assertFalse(self.node(raw, canonicalize(bad), hook=hook)["valid"])

    def test_cose_unicode_scalars_pretty_json_and_no_normalization_match_python(self):
        values = ["中文", "😀", "é", "e\u0301", "\U00010000", "\ue000", "\ufffd", "\U0010ffff",
                  "\0\b\t\n\f\r", "a\u2028b\u2029c", "quote\"/\\", "ASCII"]
        raws = [self.primitive(value) for value in values]
        raws.extend([json.dumps(json.loads(raws[0]), ensure_ascii=True, indent=2).encode(), b"\n " + raws[0] + b" \r\n"])
        self.assertTrue(all(self.cose_checks(self.cases(raws))))
        message = json.loads(raws[2])
        message["intentId"] = "e\u0301"
        self.assertEqual([False], self.cose_checks(self.cases([canonicalize(message)])))

    def test_cose_unicode_kid_and_cbor_length_boundaries_use_independent_verifiers(self):
        message = json.loads(transcript()[0][0])
        message["intentId"] = "意图-😀"
        module = str(archive.ROOT.parent / "6g-rdinp-v0.4-draft" / "security" / "rdinp_crypto.js")
        code = "const c=require('node:crypto'),m=require(%s),p=JSON.parse(require('node:fs').readFileSync(0,'utf8'));const k=c.generateKeyPairSync('ec',{namedCurve:'P-256'});delete p.message.signature;const signed={...p.message,signature:m.signEnvelope(p.message,{alg:'ES256',format:'COSE-SIGN1-DETACHED',kid:p.kid,nonce:p.nonce,scope:'RDINP-COMPOSITION-V0.5-CANDIDATE'},k.privateKey)};process.stdout.write(JSON.stringify({raw:m.jcsCanonicalize(signed).toString('base64'),pem:k.publicKey.export({type:'spki',format:'pem'})}));" % json.dumps(module)
        kid = "测试密钥-😀"
        output = subprocess.check_output([NODE, "-e", code], input=json.dumps({
            "message": message, "kid": kid, "nonce": "本地随机数-😀"}).encode(), timeout=15)
        generated = json.loads(output)
        self.assertEqual([True], self.cose_checks([(base64.b64decode(generated["raw"]), generated["pem"], kid)]))
        # Primitive-only header length coverage, not message Schema or MTU claims.
        raws = [self.primitive(nonce="a" * count) for count in (23, 24, 255, 256, 65535, 65536)]
        self.assertTrue(all(self.cose_checks(self.cases(raws))))

    def test_cose_unused_base64url_pad_bits_remain_historical_acceptance_not_wire_identity(self):
        for length in range(1, 4):
            raw = self.primitive(nonce="a" * length)
            message = json.loads(raw)
            value = message["signature"]["value"]
            if len(value) % 4 in (2, 3):
                alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
                alias = value[:-1] + alphabet[alphabet.index(value[-1]) | 1]
                self.assertNotEqual(value, alias)
                message["signature"]["value"] = alias
                changed = canonicalize(message)
                self.assertEqual([True, True], self.cose_checks(self.cases([raw, changed])))
                self.assertNotEqual(hashlib.sha256(raw).hexdigest(), hashlib.sha256(changed).hexdigest())
                return
        self.fail("test fixture did not expose unused base64url pad bits")

    def test_cose_fixed_headers_outer_contract_width_and_cbor_spelling_controls(self):
        raw = self.primitive()
        original = json.loads(raw)
        artifact = decode_strict(base64.urlsafe_b64decode(original["signature"]["value"] + "=" * (-len(original["signature"]["value"]) % 4)))
        controls = []
        for index, value in ((1, {5: b"extra"}), (2, b"embedded"), (3, b"short")):
            changed = copy.deepcopy(artifact)
            changed.value[index] = value
            controls.append(cbor_encode(changed))
        controls.append(cbor_encode(Tag(19, artifact.value)))
        controls.append(cbor_encode(artifact.value))
        controls.append(cbor_encode(Tag(18, artifact.value + [None])))
        header = decode_strict(artifact.value[0])
        for key, value in ((1, -8), (4, b"wrong"), (-70000, "WRONG"), (-70001, "wrong"), (-70002, "wrong"), (5, "extra")):
            changed = copy.deepcopy(artifact)
            changed.value[0] = cbor_encode(dict(header, **{}) | {key: value})
            controls.append(cbor_encode(changed))
        original_wire = cbor_encode(artifact)
        controls.extend([original_wire + b"\x00", b"\xd8\x12" + original_wire[1:],
                         b"\xd2\x98\x04" + original_wire[2:], b"\xd2\x9f" + original_wire[2:] + b"\xff",
                         original_wire[:-1], b"\xd2\x84\x5b\xff\xff\xff\xff\xff\xff\xff\xff"])
        # Nonminimal inner byte-string lengths and protected-map spelling.
        protected = artifact.value[0]
        prefix = cbor_encode(protected)
        nonminimal = b"\x59" + len(protected).to_bytes(2, "big") + protected
        controls.append(original_wire[:2] + nonminimal + original_wire[2 + len(prefix):])
        signature_prefix = cbor_encode(artifact.value[3])
        controls.append(original_wire[:-len(signature_prefix)] + b"\x59\x00\x40" + artifact.value[3])
        changed = copy.deepcopy(artifact)
        changed.value[0] = b"\xb8\x05" + protected[1:]
        controls.append(cbor_encode(changed))
        raws = []
        for wire in controls:
            message = copy.deepcopy(original)
            message["signature"]["value"] = base64.urlsafe_b64encode(wire).rstrip(b"=").decode()
            raws.append(canonicalize(message))
        for field, value in (("nonce", "changed"), ("kid", "wrong"), ("scope", "WRONG"),
                             ("alg", "Ed25519"), ("format", JWS), ("canonicalization", "wrong"), ("value", "!")):
            changed = copy.deepcopy(original)
            changed["signature"][field] = value
            raws.append(canonicalize(changed))
        self.assertFalse(any(self.cose_checks(self.cases(raws))))

    def test_cose_malformed_json_key_curve_and_payload_controls(self):
        raw = self.primitive("ASCII")
        changed = json.loads(raw)
        changed["body"]["requestedResources"]["cpuMilli"] += 1
        raws = [canonicalize(changed), b'{"intentId":"ASCII",' + raw[1:],
                raw.replace(b'"cpuMilli":500', b'"cpuMilli":500.0'),
                raw.replace(b'"cpuMilli":500', b'"cpuMilli":5e2'),
                raw.replace(b'"cpuMilli":500', b'"cpuMilli":9007199254740992'),
                raw.replace(b'"intentId":"ASCII"', b'"intentId":"\\ud800"'),
                b"\xff", b"\xef\xbb\xbf" + raw, raw + b"{}", b"[]", b"null", b"{}"]
        self.assertFalse(any(self.cose_checks(self.cases(raws))))
        key = self.key()
        wrong = ec.generate_private_key(ec.SECP384R1()).public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
        self.assertFalse(any(self.cose_checks([(raw, wrong, key["kid"]), (raw, "invalid PEM", key["kid"]),
                                             (raw, key["publicKeySpkiPem"], "wrong"), (raw, None, key["kid"])])))

    def test_local_cose_depth_and_size_caps_are_explicit_not_formal_equivalence(self):
        module = str(archive.ROOT / "security" / "verify_cose_es256_node_v1.js")
        code = "const v=require(%s).verifyEs256Cose;process.stdout.write(JSON.stringify([v(Buffer.alloc(2*1024*1024+1),'x','x'),v(Buffer.from('['.repeat(130)+'0'+']'.repeat(130)),'x','x'),v(null,'x','x')]));" % json.dumps(module)
        result = json.loads(subprocess.check_output([NODE, "-e", code], timeout=30))
        self.assertEqual([False, False, False], result)


if __name__ == "__main__":
    unittest.main()
