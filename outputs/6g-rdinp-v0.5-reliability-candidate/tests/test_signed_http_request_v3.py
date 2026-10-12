"""Both-format signed requests on already-decoded routes; no live HTTP server."""
import base64
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

import signed_http_request_v3 as ingress
import signed_http_request_v2 as old_ingress
import local_evidence_bundle_v1 as archive
from jcs_integer_profile import canonicalize
from negotiation_message import audit_http_request_route_bytes as old_route
from tests import test_signed_local_evidence_bundle_v1 as fixtures
from tests.test_negotiation_message_pair import PLAN_RAW

NODE = shutil.which("node")
JWS, COSE = fixtures.FORMATS
FALSE_GATES = ("trustRootQualified", "senderKeyOwnershipAuthenticated", "keyValidityAndRevocationVerified",
               "noncePersistenceVerified", "planSourceAuthenticated", "timingContractDigestVerified",
               "compositionProfileQualified", "responseBindingVerified", "operationPrerequisitesVerified",
               "requestAttemptHistoryVerified",
               "resourceEffectsIndependentlyVerified", "deadlineIndependentlyVerified", "futureLossBoundQualified",
               "safeToApplyResourceEffect", "hostEvidenceQualified", "fullProtocolQualified")


@unittest.skipUnless(NODE, "No Node runtime; no request route cross-implementation evidence")
class SignedHttpRequestV3Tests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.SignedLocalEvidenceBundleTests(methodName="runTest")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def requests(self, format, reject=False, unicode=True):
        raw, bindings = self.fixture.build(format, reject=reject, unicode=unicode)
        bundle = json.loads(raw)
        key = next(item for item in json.loads(bindings)["bindings"] if item["role"] == "INITIATOR")
        return [(base64.b64decode(bundle["wires"][phase["selectedRequestWireSha256"]]), key) for phase in bundle["phases"]]

    def args(self, raw, key, plan=PLAN_RAW):
        message = json.loads(raw)
        return [plan, raw, "intents" if message["messageType"] == "INTENT_REQUEST" else "commits",
                message["negotiationId"], message["phaseId"], message["sender"]["agentId"],
                message["recipient"]["agentId"], key["kid"], key["publicKeySpkiPem"]]

    def checks(self, cases, expected, hook="", node_expected=None):
        module = str(archive.ROOT / "signed_http_request_node_v1.js")
        payload = []
        for args in cases:
            payload.append([base64.b64encode(raw).decode() if type(raw) is bytes else raw for raw in args[:2]] + args[2:])
        code = "const fs=require('node:fs'),p=JSON.parse(fs.readFileSync(0,'utf8')),v=require(%s);%s;process.stdout.write(JSON.stringify(p.map(x=>v.auditSignedHttpRequest(...x.map((a,i)=>i<2&&typeof a==='string'?Buffer.from(a,'base64'):a)))));" % (json.dumps(module), hook)
        process = subprocess.run([NODE, "-e", code], input=json.dumps(payload, ensure_ascii=True).encode(),
                                 capture_output=True, timeout=30, cwd=archive.ROOT)
        self.assertEqual(0, process.returncode, process.stderr.decode())
        node = json.loads(process.stdout)
        py = [ingress.audit_signed_http_request_bytes(*args) for args in cases]
        wants = expected if type(expected) is list else [expected] * len(cases)
        self.assertEqual(wants, [item["valid"] for item in py], [item["errors"] for item in py])
        node_wants = wants if node_expected is None else node_expected
        self.assertEqual(node_wants, [item["valid"] for item in node], [item["errors"] for item in node])
        for p, n in zip(py, node):
            for field in FALSE_GATES:
                self.assertIs(p[field], False, field)
                self.assertIs(n[field], False, field)
            if p["valid"] and n["valid"]:
                for field in ("signatureScope", "signatureFormat", "planWireSha256", "requestWireSha256",
                              "requestJcsSha256", "requestBinding"):
                    self.assertEqual(p[field], n[field], field)
                for field in ("signatureVerified", "wireMessageSchemaValidated", "planArithmeticValidated",
                              "planByteBindingVerified", "routeBindingVerified", "callerIdentityMatched", "callerKeyBindingMatched"):
                    self.assertIs(p[field], True, field)
                    self.assertIs(n[field], True, field)
        return py, node

    def resign(self, raw, format, **fields):
        message = json.loads(raw)
        message.update(fields)
        return self.fixture.sign(message, format)

    def test_all_four_phases_and_two_reject_phases_in_both_formats(self):
        cases = []
        for format in (JWS, COSE):
            for reject in (False, True):
                for unicode in (False, True):
                    cases.extend(self.args(raw, key) for raw, key in self.requests(format, reject, unicode))
        self.checks(cases, True)

    def test_historical_jws_only_ingress_is_preserved_cose_expansion_is_versioned(self):
        for format in (JWS, COSE):
            raw, key = self.requests(format)[0]
            args = self.args(raw, key)
            self.assertTrue(old_route(*args[:5])["valid"])
            self.assertEqual(format == JWS, old_ingress.audit_signed_http_request_bytes(*args)["valid"])
            self.checks([args], True)

    def test_unicode_agent_kid_nonce_and_decoded_route_ids_are_exact_not_normalized(self):
        baseline = str(archive.ROOT.parent / "6g-rdinp-v0.4-draft" / "security" / "rdinp_crypto.js")
        code = "const c=require('node:crypto'),m=require(%s),p=JSON.parse(require('node:fs').readFileSync(0,'utf8'));const k=c.generateKeyPairSync('ec',{namedCurve:'P-256'});delete p.message.signature;const signed={...p.message,signature:m.signEnvelope(p.message,{alg:'ES256',format:p.format,kid:p.kid,nonce:'请求-😀',scope:'RDINP-COMPOSITION-V0.5-CANDIDATE'},k.privateKey)};process.stdout.write(JSON.stringify({raw:m.jcsCanonicalize(signed).toString('base64'),pem:k.publicKey.export({type:'spki',format:'pem'})}));" % json.dumps(baseline)
        cases, wants = [], []
        for format in (JWS, COSE):
            raw, _ = self.requests(format)[0]
            message = json.loads(raw)
            message["sender"]["agentId"] = "发起方-😀"
            message["recipient"]["agentId"] = "响应方-😀"
            message["negotiationId"] = "协商/字面%2F-😀-é"
            message["requestId"] = message["operationId"] = "操作-😀"
            kid = "临时公钥-😀"
            generated = json.loads(subprocess.check_output([NODE, "-e", code],
                input=json.dumps({"message": message, "format": format, "kid": kid}, ensure_ascii=True).encode(), timeout=15))
            raw = base64.b64decode(generated["raw"])
            args = self.args(raw, {"kid": kid, "publicKeySpkiPem": generated["pem"]})
            cases.append(args); wants.append(True)
            for index, value in ((3, message["negotiationId"].replace("é", "e\u0301")),
                                 (3, message["negotiationId"].replace("%2F", "/")),
                                 (5, "发起方"), (7, "临时公钥")):
                changed = list(args); changed[index] = value
                cases.append(changed); wants.append(False)
        self.checks(cases, wants)

    def test_signed_unknown_fields_versions_and_numeric_types_still_fail_closed(self):
        cases = []
        for format in (JWS, COSE):
            raw, key = self.requests(format)[0]
            message = json.loads(raw)
            for fields in ({"approved": True}, {"version": "0.4"}, {"messageAttempt": True},
                           {"messageAttempt": "1"}, {"messageType": "UNKNOWN"},
                           {"createdAt": "not-a-time"}, {"compositionProfileDigest": "wrong"}):
                signed = self.fixture.sign(dict(message, **fields), format)
                cases.append(self.args(signed, key))
        self.checks(cases, False)

    def test_route_family_phase_identity_types_and_no_implicit_url_decoding(self):
        cases = []
        for format in (JWS, COSE):
            for raw, key in self.requests(format):
                original = self.args(raw, key)
                for index, value in ((2, "wrong"), (2, None), (2, []), (2, "INTENT_REQUEST"),
                                     (3, "wrong"), (3, None), (3, "%6Eeg-1"), (3, "neg-1/extra"),
                                     (4, "wrong"), (4, None), (4, "INTENT_INITIAL%00"),
                                     (2, "commits" if original[2] == "intents" else "intents")):
                    changed = list(original)
                    changed[index] = value
                    cases.append(changed)
                changed = list(original)
                changed[4] = "INTENT_REPLAY" if original[4] == "INTENT_INITIAL" else "INTENT_INITIAL"
                cases.append(changed)
        self.checks(cases, False)

    def test_signature_valid_wrong_roles_self_identity_request_and_response_direction_reject(self):
        cases = []
        for format in (JWS, COSE):
            raw, key = self.requests(format)[0]
            message = json.loads(raw)
            same = copy.deepcopy(message)
            same["recipient"]["agentId"] = same["sender"]["agentId"]
            changed = self.fixture.sign(same, format)
            cases.append(self.args(changed, key))
            for field, role in (("sender", "RESPONDER"), ("recipient", "INITIATOR")):
                wrong = copy.deepcopy(message)
                wrong[field]["role"] = role
                if field == "sender":
                    wrong[field]["agentId"] = "agent-s"  # Existing memory-only responder signing key.
                changed = self.fixture.sign(wrong, format)
                cases.append(self.args(changed, key))
            bundle_raw, bindings = self.fixture.build(format, unicode=True)
            bundle = json.loads(bundle_raw)
            response = base64.b64decode(bundle["wires"][bundle["phases"][0]["selectedResponseWireSha256"]])
            args = self.args(raw, key)
            args[1] = response
            cases.append(args)
        self.checks(cases, False)

    def test_exact_raw_plan_digest_not_semantic_json_spelling_equivalence(self):
        cases = []
        wants = []
        changed_plan = json.dumps(json.loads(PLAN_RAW), indent=2, ensure_ascii=True).encode()
        self.assertNotEqual(PLAN_RAW, changed_plan)
        digest = hashlib.sha256(changed_plan).hexdigest()
        for format in (JWS, COSE):
            raw, key = self.requests(format)[0]
            cases.append(self.args(raw, key, changed_plan)); wants.append(False)
            resigned = self.resign(raw, format, phasePlanSha256=digest)
            cases.append(self.args(resigned, key, changed_plan)); wants.append(True)
        self.checks(cases, wants)

    def test_plan_burst_formula_guard_deadline_order_lease_and_integer_overflow_reject_before_crypto(self):
        original = json.loads(PLAN_RAW)
        plans = []
        for field, value in (("maxAttempts", 8), ("completionGuardMs", 469), ("phaseDeadlineMs", 470),
                             ("retryIntervalMs", 0), ("requestLossBurstBound", 17),
                             ("transitionBudgetMs", -1), ("responseType", "COMMIT_RECEIPT")):
            plan = copy.deepcopy(original)
            plan["phases"][0][field] = value
            plans.append(plan)
        for field, value in (("terminalDeadlineMs", 1900), ("maxWireDatagrams", 71),
                             ("resourceLeaseMs", 2000), ("resourceReleaseDeadlineMs", 2100),
                             ("qualificationStatus", "QUALIFIED"), ("approved", True)):
            plans.append(dict(original, **{field: value}))
        plan = copy.deepcopy(original)
        plan["phases"].reverse()
        plans.append(plan)
        plan = copy.deepcopy(original)
        plan["phases"][0]["retryIntervalMs"] = 9007199254740991
        plans.append(plan)
        cases = []
        for format in (JWS, COSE):
            raw, key = self.requests(format)[0]
            for plan in plans:
                plan_raw = canonicalize(plan)
                resigned = self.resign(raw, format, phasePlanSha256=hashlib.sha256(plan_raw).hexdigest())
                cases.append(self.args(resigned, key, plan_raw))
        self.checks(cases, False)

    def test_message_attempt_limits_use_exact_phase_plan_not_global_schema_289(self):
        cases, wants = [], []
        for format in (JWS, COSE):
            for raw, key in self.requests(format):
                for attempt, wanted in ((1, True), (9, True), (10, False), (289, False), (0, False)):
                    resigned = self.resign(raw, format, messageAttempt=attempt)
                    cases.append(self.args(resigned, key)); wants.append(wanted)
        self.checks(cases, wants)

    def test_caller_id_kid_key_types_and_wrong_public_keys_or_private_material_reject(self):
        wrong_curve = ec.generate_private_key(ec.SECP384R1()).public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
        private = ec.generate_private_key(ec.SECP256R1()).private_bytes(serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
        cases = []
        for format in (JWS, COSE):
            raw, key = self.requests(format)[0]
            _, keys = self.fixture.signer(format)
            wrong = next(item["publicKeySpkiPem"] for item in json.loads(keys)["bindings"] if item["role"] == "RESPONDER")
            original = self.args(raw, key)
            for index, value in ((5, "wrong"), (5, None), (6, "wrong"), (6, None), (7, "wrong"),
                                 (7, None), (8, None), (8, "invalid PEM"), (8, wrong), (8, wrong_curve),
                                 (8, private), (8, "公钥")):
                changed = list(original); changed[index] = value; cases.append(changed)
        self.checks(cases, False)

    def test_bad_signatures_nonce_header_payload_and_unsupported_algorithm_reject(self):
        cases = []
        for format in (JWS, COSE):
            raw, key = self.requests(format)[0]
            original = json.loads(raw)
            for field, value in (("nonce", "changed"), ("scope", "WRONG"), ("canonicalization", "wrong"),
                                 ("alg", "Ed25519"), ("format", "unsupported"), ("value", "!")):
                changed = copy.deepcopy(original)
                changed["signature"][field] = value
                cases.append(self.args(canonicalize(changed), key))
            changed = copy.deepcopy(original)
            changed["body"]["requestedResources"]["cpuMilli"] += 1
            cases.append(self.args(canonicalize(changed), key))
            changed = copy.deepcopy(original)
            changed["intentId"] = "tampered"
            cases.append(self.args(canonicalize(changed), key))
        self.checks(cases, False)

    def test_pretty_escaped_reordered_json_keeps_logical_request_hash_not_wire_hash(self):
        for format in (JWS, COSE):
            raw, key = self.requests(format)[0]
            message = json.loads(raw)
            variants = [raw, json.dumps(dict(reversed(list(message.items()))), indent=2, ensure_ascii=True).encode(),
                        b"\n " + raw + b" \r\n"]
            py, _ = self.checks([self.args(value, key) for value in variants], True)
            self.assertEqual(1, len({item["requestJcsSha256"] for item in py}))
            self.assertEqual(3, len({item["requestWireSha256"] for item in py}))

    def test_historical_artifact_pad_bit_alias_verifies_but_changes_signed_object_link_digest(self):
        alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
        for format in (JWS, COSE):
            raw, key = self.requests(format)[0]
            for length in range(1, 4):
                raw = self.fixture.sign(json.loads(raw), format, "n" * length)
                message = json.loads(raw)
                value = message["signature"]["value"]
                tail = value.split(".")[-1]
                if len(tail) % 4 in (2, 3):
                    alias = tail[:-1] + alphabet[alphabet.index(tail[-1]) | 1]
                    message["signature"]["value"] = value[:-len(tail)] + alias
                    changed = canonicalize(message)
                    py, _ = self.checks([self.args(raw, key), self.args(changed, key)], True)
                    self.assertNotEqual(py[0]["requestWireSha256"], py[1]["requestWireSha256"])
                    self.assertNotEqual(py[0]["requestJcsSha256"], py[1]["requestJcsSha256"])
                    self.assertEqual(py[0]["requestBinding"], py[1]["requestBinding"])
                    break
            else:
                self.fail("fixture did not expose historical unused pad bits")

    def test_raw_byte_api_rejects_nonbytes_or_nonbuffer_before_processing(self):
        raw, key = self.requests(JWS)[0]
        original = self.args(raw, key)
        for index in (0, 1):
            for value in (None, "not bytes", bytearray(b"{}"), 1, []):
                changed = list(original); changed[index] = value
                self.assertFalse(ingress.audit_signed_http_request_bytes(*changed)["valid"])
        module = str(archive.ROOT / "signed_http_request_node_v1.js")
        code = "const v=require(%s).auditSignedHttpRequest,p=JSON.parse(require('node:fs').readFileSync(0,'utf8')),a=[Buffer.from(p.plan,'base64'),Buffer.from(p.raw,'base64'),...p.rest],out=[];for(const i of [0,1])for(const value of [null,'not Buffer',new Uint8Array([1]),1,[]]){const x=[...a];x[i]=value;out.push(v(...x).valid);}process.stdout.write(JSON.stringify(out));" % json.dumps(module)
        output = subprocess.check_output([NODE, "-e", code], input=json.dumps({
            "plan": base64.b64encode(PLAN_RAW).decode(), "raw": base64.b64encode(raw).decode(),
            "rest": original[2:]}).encode(), timeout=30)
        self.assertEqual([False] * 10, json.loads(output))

    def test_malformed_json_unsafe_number_oversize_and_deep_bytes_fail_closed(self):
        cases = []
        for format in (JWS, COSE):
            raw, key = self.requests(format, unicode=False)[0]
            original = self.args(raw, key)
            inputs = [b"\xff", b"\xef\xbb\xbf" + raw, raw + b"{}", b"[]", b"null", b"{}",
                      b'{"protocol":"6G-RDINP",' + raw[1:],
                      raw.replace(b'"cpuMilli":500', b'"cpuMilli":500.0'),
                      raw.replace(b'"cpuMilli":500', b'"cpuMilli":5e2'),
                      raw.replace(b'"cpuMilli":500', b'"cpuMilli":9007199254740992'),
                      raw.replace(b'"intentId":"intent-1"', b'"intentId":"\\ud800"'),
                      b"[" * 1500 + b"0" + b"]" * 1500, b"x" * (2 * 1024 * 1024 + 1)]
            # Ensure the surrogate control really changes the fixture spelling.
            if inputs[10] == raw:
                item = json.loads(raw)
                inputs[10] = json.dumps(dict(item, intentId="\ud800"), ensure_ascii=True).encode()
            for value in inputs:
                changed = list(original); changed[1] = value; cases.append(changed)
            for value in (b"\xff", b"[]", b"{}", b"[" * 1500 + b"0" + b"]" * 1500, b"x" * (2 * 1024 * 1024 + 1)):
                changed = list(original); changed[0] = value; cases.append(changed)
        self.checks(cases, False)

    def test_python_and_node_dependency_pins_fail_closed_and_checked_schema_read_once(self):
        raw, key = self.requests(JWS)[0]
        args = self.args(raw, key)
        original_read = Path.read_bytes
        for name in ingress.PINS:
            target = ingress.ROOT / name
            def read(path):
                value = original_read(path)
                return value + b" " if path == target else value
            with patch.object(Path, "read_bytes", read):
                self.assertFalse(ingress.audit_signed_http_request_bytes(*args)["valid"], name)
        schema_names = ("negotiation-message.schema.json", "negotiation-phase-plan.schema.json")
        reads = {name: 0 for name in schema_names}
        def once(path):
            if path.name in reads:
                reads[path.name] += 1
                if reads[path.name] > 1:
                    return b"{}"
            return original_read(path)
        with patch.object(Path, "read_bytes", once):
            accepted = ingress.audit_signed_http_request_bytes(*args)
        self.assertTrue(accepted["valid"], accepted["errors"])
        self.assertEqual({name: 1 for name in schema_names}, reads)
        module = str(archive.ROOT / "signed_http_request_node_v1.js")
        pins = json.loads(subprocess.check_output([NODE, "-e", "process.stdout.write(JSON.stringify(require(%s).PINS))" % json.dumps(module)]))
        for name in pins:
            hook = "const original=fs.readFileSync;fs.readFileSync=function(file,...args){const value=original(file,...args);return String(file).replaceAll('\\\\','/').endsWith(%s)?Buffer.concat([value,Buffer.from(' ')]):value;}" % json.dumps('/' + name)
            self.checks([args], [True], hook=hook, node_expected=[False])
        hook = "let reads=0;const original=fs.readFileSync;fs.readFileSync=function(file,...args){if(String(file).endsWith('negotiation-message.schema.json')&&++reads>1)return Buffer.from('{}');return original(file,...args);};"
        self.checks([args], True, hook=hook)


if __name__ == "__main__":
    unittest.main()
