import base64
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
import unittest
from unittest.mock import patch

import d7_identity_chain_v3 as chain
from d7_identity_chain_v3 import (IDENTITY, audit_identity_chain,
                                  audit_schedule_registry, build_identity_chain,
                                  encode)


def fixture():
    schedule = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "recordVersion": "rdinp-v3b0-statistical-claim-schedule-v1",
        "recordId": "RDINP-V3-B0-STATISTICAL-CLAIM-SCHEDULE-V1-20260924",
        "recordStatus": "OPEN_FOR_OWNER_INPUT", "decisionId": "D7",
        "sourceInputs": {
            "intakePath": "outputs/rdinp-v3b0-owner-decision-intake-v2-20260924.json",
            "intakeSha256": "0" * 64,
            "inventoryPath": "outputs/rdinp-v3b0-clock-qualification-v3-timing-claim-inventory-v3-20260924.json",
            "inventorySha256": "0" * 64,
            "statisticalMathPath": "outputs/rdinp_v3b0_statistical_math.py",
            "statisticalMathSha256": "0" * 64,
        },
        "sampleSizeMethod": None, "sampleSizeMethodEvidenceRef": None,
        "claimConstruction": None, "coverageMode": None,
        "runtimeDomain": None,
        "strata": [
            {"stratumId": "S-A", "runtimeStratumId": "RT-LAB",
             "runtimeDefinition": "synthetic test runtime",
             "faultStratumId": "B2-REQ",
             "faultDefinition": "synthetic test fault"},
            {"stratumId": "S-B", "runtimeStratumId": "RT-LAB",
             "runtimeDefinition": "synthetic test runtime",
             "faultStratumId": "B2-REQ",
             "faultDefinition": "synthetic test fault"},
        ],
        "claims": [
            {"claimId": "C-A", "operationClassId": "probe",
             "stratumId": "S-A", "metric": "JOINT_D_RMAX"},
            {"claimId": "C-B", "operationClassId": "probe",
             "stratumId": "S-B", "metric": "JOINT_D_RMAX"},
        ],
        "excludedCells": [], "protocolDecisionFrozen": False,
        "approved": False, "formalHostRunAllowed": False,
        "notAReleaseManifest": True, "notAnApproval": True,
    }
    schedule_raw = encode(schedule)
    claims = []
    for claim_id, stratum_id in (("C-A", "S-A"), ("C-B", "S-B")):
        claims.append({
            "claimId": claim_id, "operationClassId": "probe",
            "stratumId": stratum_id, "runtimeStratumId": "RT-LAB",
            "faultStratumId": "B2-REQ", "claimMetric": "JOINT_D_AND_RMAX",
            "initiator": "CLIENT", "rtoNs": "80000000",
            "maxRetryDispatchLagNs": "100000", "maxSuccessfulResponseLatencyNs": "70000000",
            "strictA9MarginNs": "9200000", "minimumRetryTransitions": 8,
            "allowedTerminalSemantics": ["RESPONSE_ACCEPTED"],
            "independentBlockIds": ["BLOCK-1"],
        })
    registry = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "registryVersion": "rdinp-v3b0-registered-claim-registry-v3-candidate",
        "registryStatus": "CANDIDATE", "protocolVersion": "v3b0q-qualification-v3",
        "sourcePreregistrationSha256": "0" * 64,
        "sourceD7ScheduleSha256": hashlib.sha256(schedule_raw).hexdigest(),
        "claims": claims, "approved": False, "formalHostRunAllowed": False,
    }
    return schedule_raw, registry


def fixture_with_source_bytes():
    schedule_raw, registry = fixture()
    schedule = json.loads(schedule_raw)
    source_bytes = {}
    for path_field, sha_field in (("intakePath", "intakeSha256"),
                                  ("inventoryPath", "inventorySha256"),
                                  ("statisticalMathPath", "statisticalMathSha256")):
        path = schedule["sourceInputs"][path_field]
        raw = ("synthetic source bytes for " + path).encode("utf-8")
        source_bytes[path] = raw
        schedule["sourceInputs"][sha_field] = hashlib.sha256(raw).hexdigest()
    schedule_raw = encode(schedule)
    registry["sourceD7ScheduleSha256"] = hashlib.sha256(schedule_raw).hexdigest()
    return schedule_raw, registry, source_bytes


class D7SourceStratumIdentityV3Tests(unittest.TestCase):
    def test_python_rejects_schema_byte_drift_at_every_layer(self):
        schedule_raw, registry = fixture()
        registry_raw = encode(registry)
        built = build_identity_chain(schedule_raw, registry_raw)
        original_read = Path.read_bytes
        for label, relative_path in chain.SCHEMAS.items():
            target = Path(relative_path).name

            def changed_read(path, target=target):
                raw = original_read(path)
                return raw + b" " if path.name == target else raw

            with self.subTest(schema=label), patch.object(Path, "read_bytes", changed_read):
                with self.assertRaisesRegex(ValueError, label + " schema SHA-256 mismatch"):
                    audit_identity_chain(schedule_raw, registry_raw,
                                         built["planRaw"], built["evaluationRaw"])

    def test_optional_preregistration_bytes_retain_v2_source_pin_gate(self):
        schedule_raw, registry = fixture()
        preregistration_raw = b"synthetic preregistration candidate\n"
        registry["sourcePreregistrationSha256"] = hashlib.sha256(
            preregistration_raw).hexdigest()
        registry_raw = encode(registry)
        absent = build_identity_chain(schedule_raw, registry_raw)
        self.assertFalse(absent["audit"]["preregistrationBytesVerified"])
        checked = build_identity_chain(schedule_raw, registry_raw,
                                       preregistration_raw=preregistration_raw)
        self.assertTrue(checked["audit"]["preregistrationBytesVerified"])
        self.assertFalse(checked["audit"]["freezeReady"])
        for changed in (preregistration_raw + b" ", "not raw bytes"):
            with self.subTest(changed=changed):
                with self.assertRaisesRegex(ValueError, "preregistration"):
                    audit_identity_chain(schedule_raw, registry_raw,
                                         checked["planRaw"], checked["evaluationRaw"],
                                         preregistration_raw=changed)

    def test_node_optional_preregistration_pin_matches_and_rejects_tamper(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js not installed")
        schedule_raw, registry = fixture()
        preregistration_raw = b"synthetic preregistration candidate\n"
        registry["sourcePreregistrationSha256"] = hashlib.sha256(
            preregistration_raw).hexdigest()
        registry_raw = encode(registry)
        chain = build_identity_chain(schedule_raw, registry_raw)
        payload = {
            "scheduleBase64": base64.b64encode(schedule_raw).decode("ascii"),
            "registryBase64": base64.b64encode(registry_raw).decode("ascii"),
            "planBase64": base64.b64encode(chain["planRaw"]).decode("ascii"),
            "evaluationBase64": base64.b64encode(chain["evaluationRaw"]).decode("ascii"),
            "preregistrationBase64": base64.b64encode(preregistration_raw).decode("ascii"),
        }
        script = Path(__file__).with_name("verify_identity_chain_v3_node.js")
        passed = subprocess.run([node, str(script)], input=json.dumps(payload),
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(0, passed.returncode, passed.stderr + passed.stdout)
        self.assertTrue(json.loads(passed.stdout)["preregistrationBytesVerified"])
        payload["preregistrationBase64"] = base64.b64encode(
            preregistration_raw + b" ").decode("ascii")
        failed = subprocess.run([node, str(script)], input=json.dumps(payload),
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(1, failed.returncode)
        self.assertFalse(json.loads(failed.stdout)["preregistrationBytesVerified"])

    def test_caller_supplied_source_bytes_match_all_three_pins(self):
        schedule_raw, registry, source_bytes = fixture_with_source_bytes()
        chain = build_identity_chain(schedule_raw, encode(registry),
                                     source_inputs_raw=source_bytes)
        self.assertTrue(chain["audit"]["sourceInputBytesVerified"])
        self.assertFalse(chain["audit"]["hostQualified"])
        self.assertEqual("SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED",
                         chain["audit"]["qualificationStatus"])

    def test_source_bytes_missing_extra_wrong_type_and_tamper_rejected(self):
        schedule_raw, registry, source_bytes = fixture_with_source_bytes()
        registry_raw = encode(registry)
        path = next(iter(source_bytes))
        for changed in ({key: value for key, value in source_bytes.items()
                         if key != path},
                        dict(source_bytes, unexpected=b"extra"),
                        dict(source_bytes, **{path: "not bytes"}),
                        dict(source_bytes, **{path: b"tampered"})):
            with self.subTest(changed=changed):
                with self.assertRaisesRegex(ValueError, "source input"):
                    audit_schedule_registry(schedule_raw, registry_raw,
                                            source_inputs_raw=changed)

    def test_rehashed_schedule_with_false_source_pin_fails_byte_check(self):
        schedule_raw, registry, source_bytes = fixture_with_source_bytes()
        schedule = json.loads(schedule_raw)
        schedule["sourceInputs"]["intakeSha256"] = "f" * 64
        changed = encode(schedule)
        registry["sourceD7ScheduleSha256"] = hashlib.sha256(changed).hexdigest()
        with self.assertRaisesRegex(ValueError, "source input SHA-256 mismatch"):
            audit_schedule_registry(changed, encode(registry),
                                    source_inputs_raw=source_bytes)

    def test_node_source_byte_gate_matches_and_rejects_tamper(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js not installed")
        schedule_raw, registry, source_bytes = fixture_with_source_bytes()
        registry_raw = encode(registry)
        chain = build_identity_chain(schedule_raw, registry_raw)
        payload = {
            "scheduleBase64": base64.b64encode(schedule_raw).decode("ascii"),
            "registryBase64": base64.b64encode(registry_raw).decode("ascii"),
            "planBase64": base64.b64encode(chain["planRaw"]).decode("ascii"),
            "evaluationBase64": base64.b64encode(chain["evaluationRaw"]).decode("ascii"),
            "sourceInputsBase64": {path: base64.b64encode(raw).decode("ascii")
                                   for path, raw in source_bytes.items()},
        }
        script = Path(__file__).with_name("verify_identity_chain_v3_node.js")
        passed = subprocess.run([node, str(script)], input=json.dumps(payload),
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(0, passed.returncode, passed.stderr + passed.stdout)
        result = json.loads(passed.stdout)
        self.assertTrue(result["sourceInputBytesVerified"])
        self.assertTrue(result["sourceScheduleSchemaValidated"])
        self.assertFalse(result["hostQualified"])
        path = next(iter(source_bytes))
        for changed in ({key: value for key, value in payload["sourceInputsBase64"].items()
                         if key != path},
                        dict(payload["sourceInputsBase64"], **{path: base64.b64encode(
                            b"tampered").decode("ascii")})):
            with self.subTest(changed=changed):
                payload["sourceInputsBase64"] = changed
                failed = subprocess.run([node, str(script)], input=json.dumps(payload),
                                        capture_output=True, text=True, timeout=10)
                self.assertEqual(1, failed.returncode)
                self.assertFalse(json.loads(failed.stdout)["sourceInputBytesVerified"])

    def test_rehashed_unknown_source_schedule_field_is_rejected(self):
        schedule_raw, registry = fixture()
        schedule = json.loads(schedule_raw)
        schedule["unreviewedExtra"] = "shadow"
        changed = encode(schedule)
        registry["sourceD7ScheduleSha256"] = hashlib.sha256(changed).hexdigest()
        with self.assertRaisesRegex(ValueError, "schedule schema invalid"):
            audit_schedule_registry(changed, encode(registry))

    def test_rehashed_source_field_type_and_approval_are_rejected(self):
        for mutate in (lambda value: value["strata"][0].update(
                           {"faultDefinition": 17}),
                       lambda value: value.update({"approved": True})):
            with self.subTest(mutate=mutate):
                schedule_raw, registry = fixture()
                schedule = json.loads(schedule_raw)
                mutate(schedule)
                changed = encode(schedule)
                registry["sourceD7ScheduleSha256"] = hashlib.sha256(changed).hexdigest()
                with self.assertRaisesRegex(ValueError, "schedule schema invalid"):
                    audit_schedule_registry(changed, encode(registry))

    def test_node_rejects_rehashed_source_shape_mutations(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js not installed")
        script = Path(__file__).with_name("verify_identity_chain_v3_node.js")
        mutations = (
            lambda source: source.update({"unreviewedExtra": "shadow"}),
            lambda source: source["strata"][0].update({"faultDefinition": 17}),
            lambda source: source.update({"approved": True}),
            lambda source: source["sourceInputs"].update({"extraPath": "shadow"}),
            lambda source: source["claims"][0].update({"unreviewedExtra": True}),
            lambda source: source.update({"runtimeDomain": "  "}),
            lambda source: source["excludedCells"].append({
                "operationClassId": "probe", "stratumId": "S-A", "metric": "D",
                "rationale": "synthetic", "evidenceRefs": ["ref-1", "ref-1"]}),
        )
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                source_raw, registry = fixture()
                original = build_identity_chain(source_raw, encode(registry))
                source = json.loads(source_raw)
                mutate(source)
                source_raw = encode(source)
                registry["sourceD7ScheduleSha256"] = hashlib.sha256(source_raw).hexdigest()
                registry_raw = encode(registry)
                plan = json.loads(original["planRaw"])
                plan["sourceRegistrySha256"] = hashlib.sha256(registry_raw).hexdigest()
                plan_raw = encode(plan)
                evaluation = json.loads(original["evaluationRaw"])
                evaluation["sourcePlanSha256"] = hashlib.sha256(plan_raw).hexdigest()
                payload = {
                    "scheduleBase64": base64.b64encode(source_raw).decode("ascii"),
                    "registryBase64": base64.b64encode(registry_raw).decode("ascii"),
                    "planBase64": base64.b64encode(plan_raw).decode("ascii"),
                    "evaluationBase64": base64.b64encode(encode(evaluation)).decode("ascii"),
                }
                result = subprocess.run([node, str(script)], input=json.dumps(payload),
                                        capture_output=True, text=True, timeout=10)
                self.assertEqual(1, result.returncode, result.stderr + result.stdout)
                self.assertFalse(json.loads(result.stdout)["sourceScheduleSchemaValidated"])

    def test_node_rejects_rehashed_downstream_shape_mutations(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js not installed")
        script = Path(__file__).with_name("verify_identity_chain_v3_node.js")
        cases = (
            ("registry", lambda registry, plan, evaluation:
             registry["claims"][0].update({"minimumRetryTransitions": 9})),
            ("registry", lambda registry, plan, evaluation:
             registry["claims"][0].update({"minimumRetryTransitions": 0})),
            ("plan", lambda registry, plan, evaluation:
             plan["keys"][0].update({"unreviewedExtra": "shadow"})),
            ("evaluation", lambda registry, plan, evaluation:
             evaluation["entries"][0].update({"result": "QUALIFIED"})),
        )
        for index, (label, mutate) in enumerate(cases):
            with self.subTest(layer=label, mutation=index):
                source_raw, registry = fixture()
                chain = build_identity_chain(source_raw, encode(registry))
                plan = json.loads(chain["planRaw"])
                evaluation = json.loads(chain["evaluationRaw"])
                mutate(registry, plan, evaluation)
                registry_raw = encode(registry)
                plan["sourceRegistrySha256"] = hashlib.sha256(registry_raw).hexdigest()
                plan_raw = encode(plan)
                evaluation["sourcePlanSha256"] = hashlib.sha256(plan_raw).hexdigest()
                evaluation_raw = encode(evaluation)
                with self.assertRaisesRegex(ValueError, label + " schema invalid"):
                    audit_identity_chain(source_raw, registry_raw, plan_raw, evaluation_raw)
                payload = {
                    "scheduleBase64": base64.b64encode(source_raw).decode("ascii"),
                    "registryBase64": base64.b64encode(registry_raw).decode("ascii"),
                    "planBase64": base64.b64encode(plan_raw).decode("ascii"),
                    "evaluationBase64": base64.b64encode(evaluation_raw).decode("ascii"),
                }
                result = subprocess.run([node, str(script)], input=json.dumps(payload),
                                        capture_output=True, text=True, timeout=10)
                self.assertEqual(1, result.returncode, result.stderr + result.stdout)

    def test_same_runtime_fault_pair_keeps_two_source_strata_end_to_end(self):
        schedule_raw, registry = fixture()
        registry_raw = encode(registry)
        chain = build_identity_chain(schedule_raw, registry_raw)
        plan = json.loads(chain["planRaw"])
        evaluation = json.loads(chain["evaluationRaw"])
        self.assertTrue(chain["audit"]["identityCompatible"])
        self.assertTrue(chain["audit"]["sourceScheduleSchemaValidated"])
        self.assertFalse(chain["audit"]["sourceInputBytesVerified"])
        self.assertEqual(IDENTITY, tuple(chain["audit"]["identityFields"]))
        self.assertEqual({"S-A", "S-B"}, {row["stratumId"] for row in plan["keys"]})
        self.assertEqual({"S-A", "S-B"}, {row["stratumId"] for row in evaluation["entries"]})
        self.assertTrue(all(row["result"] == "MISSING_EVIDENCE" for row in evaluation["entries"]))
        self.assertFalse(plan["approved"])
        self.assertFalse(evaluation["qualified"])
        self.assertFalse(chain["audit"]["hostQualified"])

    def test_schedule_registry_must_preserve_source_stratum_id(self):
        schedule_raw, registry = fixture()
        registry["claims"][0]["stratumId"] = "S-B"
        with self.assertRaisesRegex(ValueError, "claim C-A stratumId mismatch"):
            audit_schedule_registry(schedule_raw, encode(registry))

    def test_missing_stratum_id_rejected_by_closed_registry_schema(self):
        schedule_raw, registry = fixture()
        del registry["claims"][0]["stratumId"]
        with self.assertRaisesRegex(ValueError, "registry schema invalid"):
            audit_schedule_registry(schedule_raw, encode(registry))

    def test_stratum_substitution_in_plan_fails_even_after_repinning_evaluation(self):
        schedule_raw, registry = fixture()
        registry_raw = encode(registry)
        chain = build_identity_chain(schedule_raw, registry_raw)
        plan = json.loads(chain["planRaw"])
        plan["keys"][0]["stratumId"] = "S-B"
        plan_raw = encode(plan)
        evaluation = json.loads(chain["evaluationRaw"])
        evaluation["sourcePlanSha256"] = hashlib.sha256(plan_raw).hexdigest()
        with self.assertRaisesRegex(ValueError, "registry-to-plan seven-field identity multiset mismatch"):
            audit_identity_chain(schedule_raw, registry_raw, plan_raw, encode(evaluation))

    def test_stratum_substitution_in_evaluation_fails(self):
        schedule_raw, registry = fixture()
        registry_raw = encode(registry)
        chain = build_identity_chain(schedule_raw, registry_raw)
        evaluation = json.loads(chain["evaluationRaw"])
        evaluation["entries"][0]["stratumId"] = "S-B"
        with self.assertRaisesRegex(ValueError, "plan-to-evaluation seven-field identity multiset mismatch"):
            audit_identity_chain(schedule_raw, registry_raw, chain["planRaw"], encode(evaluation))

    def test_exact_schedule_bytes_are_pinned(self):
        schedule_raw, registry = fixture()
        with self.assertRaisesRegex(ValueError, "registry does not pin exact schedule bytes"):
            audit_schedule_registry(schedule_raw + b" ", encode(registry))

    def test_duplicate_source_stratum_id_is_rejected(self):
        schedule_raw, registry = fixture()
        schedule = json.loads(schedule_raw)
        schedule["strata"][1]["stratumId"] = "S-A"
        changed = encode(schedule)
        registry["sourceD7ScheduleSha256"] = hashlib.sha256(changed).hexdigest()
        with self.assertRaisesRegex(ValueError, "duplicate stratumId"):
            audit_schedule_registry(changed, encode(registry))

    def test_duplicate_json_keys_are_rejected(self):
        schedule_raw, registry = fixture()
        raw = encode(registry).replace(b'"registryVersion":',
                                       b'"registryVersion":"shadow","registryVersion":', 1)
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            audit_schedule_registry(schedule_raw, raw)

    def test_empty_block_list_cannot_make_vacuous_chain(self):
        schedule_raw, registry = fixture()
        registry["claims"][0]["independentBlockIds"] = []
        with self.assertRaisesRegex(ValueError, "registry schema invalid"):
            build_identity_chain(schedule_raw, encode(registry))

    def test_unknown_properties_and_approval_attempts_fail_schema(self):
        schedule_raw, registry = fixture()
        registry["claims"][0]["unreviewedExtra"] = True
        with self.assertRaisesRegex(ValueError, "registry schema invalid"):
            audit_schedule_registry(schedule_raw, encode(registry))
        _, registry = fixture()
        registry["approved"] = True
        with self.assertRaisesRegex(ValueError, "registry schema invalid"):
            audit_schedule_registry(schedule_raw, encode(registry))

    def test_independent_node_verifier_preserves_both_source_ids(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js not installed")
        schedule_raw, registry = fixture()
        registry_raw = encode(registry)
        chain = build_identity_chain(schedule_raw, registry_raw)
        evaluation = json.loads(chain["evaluationRaw"])
        payload = {
            "scheduleBase64": base64.b64encode(schedule_raw).decode("ascii"),
            "registryBase64": base64.b64encode(registry_raw).decode("ascii"),
            "planBase64": base64.b64encode(chain["planRaw"]).decode("ascii"),
            "evaluationBase64": base64.b64encode(chain["evaluationRaw"]).decode("ascii"),
        }
        script = Path(__file__).with_name("verify_identity_chain_v3_node.js")
        passed = subprocess.run([node, str(script)], input=json.dumps(payload),
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(0, passed.returncode, passed.stderr + passed.stdout)
        result = json.loads(passed.stdout)
        self.assertTrue(result["identityCompatible"])
        self.assertTrue(result["allPinnedSchemasValidated"])
        self.assertTrue(result["sourceScheduleSchemaValidated"])
        self.assertTrue(result["registrySchemaValidated"])
        self.assertTrue(result["planSchemaValidated"])
        self.assertTrue(result["evaluationSchemaValidated"])
        self.assertFalse(result["sourceInputBytesVerified"])
        self.assertIn("stratumId", result["identityFields"])
        self.assertEqual(2, result["expectedKeys"])

        evaluation["entries"][0]["stratumId"] = "S-B"
        payload["evaluationBase64"] = base64.b64encode(encode(evaluation)).decode("ascii")
        failed = subprocess.run([node, str(script)], input=json.dumps(payload),
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(1, failed.returncode)
        self.assertFalse(json.loads(failed.stdout)["identityCompatible"])

        _, registry = fixture()
        duplicate_key_raw = encode(registry).replace(
            b'"registryVersion":', b'"registryVersion":"shadow","registryVersion":', 1)
        payload["registryBase64"] = base64.b64encode(duplicate_key_raw).decode("ascii")
        failed_duplicate = subprocess.run([node, str(script)], input=json.dumps(payload),
                                          capture_output=True, text=True, timeout=10)
        self.assertEqual(1, failed_duplicate.returncode)
        self.assertIn("duplicate JSON key", json.loads(failed_duplicate.stdout)["errors"][0])


if __name__ == "__main__":
    unittest.main()
