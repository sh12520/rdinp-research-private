"""New isolated candidate tests; old suites/reports are not executed or rewritten."""
import base64
import copy
import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

import d7_executor_v1 as gate
import test_rdinp_v3b0_block_builder as old_fixture
import test_d7_identity_chain_v3 as chain_fixture


class D7ExecutorCandidateV1Tests(unittest.TestCase):
    def setUp(self):
        self.old = old_fixture.RawLedgerBlockBuilderTests(methodName="runTest")
        self.old.setUp(); self.addCleanup(self.old.tearDown)
        schedule_raw, registry = chain_fixture.fixture()
        schedule = json.loads(schedule_raw)
        for row in schedule["strata"]:
            row["runtimeStratumId"] = "SYNTHETIC-ONLY"
        self.sources = {}
        for path_field, sha_field in gate.chain.SOURCE_INPUT_FIELDS:
            path = schedule["sourceInputs"][path_field]
            raw = (gate.ROOT.parent.parent / path).read_bytes()
            self.sources[path] = raw
            schedule["sourceInputs"][sha_field] = gate.sha(raw)
        self.prereg = gate.legacy.PREREGISTRATION_PATH.read_bytes()
        for row in registry["claims"]:
            source = dict(self.old.registered_claim(), claimId=row["claimId"],
                          stratumId=row["stratumId"], faultStratumId=row["faultStratumId"],
                          independentBlockIds=["SYNTHETIC-BLOCK-1", "SYNTHETIC-BLOCK-2"])
            row.clear(); row.update(source)
        self.schedule = gate.chain.encode(schedule)
        registry["sourceD7ScheduleSha256"] = gate.sha(self.schedule)
        registry["sourcePreregistrationSha256"] = gate.sha(self.prereg)
        self.registry = gate.chain.encode(registry)
        self.plan = gate.chain.build_identity_chain(self.schedule, self.registry,
            source_inputs_raw=self.sources, preregistration_raw=self.prereg)["planRaw"]
        self.keys = json.loads(self.plan)["keys"]

    def build(self, key=None, want=True):
        key = self.keys[0] if key is None else key
        result = gate.build_execution_row_bytes(self.schedule, self.registry, self.plan,
            gate.encode(key), gate.sha(self.registry), gate.sha(self.plan), self.old.root,
            self.old.manifest_sha, "client.jsonl", "server.jsonl", old_fixture.OP_ID,
            self.sources, self.prereg)
        self.assertEqual(want, result["valid"], result["errors"])
        for name in gate.FALSE_GATES:
            self.assertIs(result[name], False)
        if not want:
            self.assertNotIn("row", result)
            self.assertNotIn("rowRaw", result)
        return result

    def aggregate(self, rows, want=True, raw=None):
        result = gate.aggregate_execution_rows_bytes(self.schedule, self.registry, self.plan,
            gate.encode(rows) if raw is None else raw, gate.sha(self.registry), gate.sha(self.plan),
            self.sources, self.prereg)
        self.assertEqual(want, result["valid"], result["errors"])
        for name in gate.FALSE_GATES:
            self.assertIs(result[name], False)
        if not want:
            self.assertNotIn("evaluation", result)
            self.assertNotIn("evaluationRaw", result)
        return result

    def test_actual_builder_receives_full_claim_and_distinct_source_strata_survive(self):
        rows = []
        for index in (0, 2):
            built = self.build(self.keys[index]); rows.append(built["row"])
            child = gate._parse(base64.b64decode(built["row"]["builderResultBase64"]), "child")
            claim = next(c for c in json.loads(self.registry)["claims"]
                         if c["claimId"] == self.keys[index]["claimId"])
            self.assertEqual(gate.sha(gate.encode(claim)), child["claimInputSha256"])
            self.assertNotIn("stratumId", child["blockRecord"])
            self.assertNotIn("faultStratumId", child["blockRecord"])
            self.assertEqual(self.keys[index], built["row"]["plannedKey"])
            self.assertFalse(built["row"]["faultStratumSemanticsVerified"])
            self.assertFalse(built["executionAuthenticated"])
        result = self.aggregate(rows)
        self.assertEqual(4, result["plannedDenominator"])
        self.assertEqual({"SYNTHETIC_PASS":2,"SYNTHETIC_FAIL":0,"MISSING_EVIDENCE":2},
                         result["resultCounts"])
        self.assertEqual({"S-A","S-B"}, {e["stratumId"] for e in result["evaluation"]["entries"]})
        self.assertEqual(result["evaluationRaw"], self.aggregate(list(reversed(rows)))["evaluationRaw"])

    def test_empty_rows_keep_denominator_and_actual_metric_failure_remains_synthetic(self):
        result = self.aggregate([])
        self.assertEqual(4, result["resultCounts"]["MISSING_EVIDENCE"])
        registry = json.loads(self.registry)
        registry["claims"][0]["minimumRetryTransitions"] = 2
        self.registry = gate.chain.encode(registry)
        self.plan = gate.chain.build_identity_chain(self.schedule, self.registry,
            source_inputs_raw=self.sources, preregistration_raw=self.prereg)["planRaw"]
        row = self.build()["row"]
        self.assertEqual("SYNTHETIC_FAIL", row["result"])
        result = self.aggregate([row])
        self.assertEqual(1, result["resultCounts"]["SYNTHETIC_FAIL"])
        self.assertEqual(3, result["resultCounts"]["MISSING_EVIDENCE"])
        self.assertFalse(result["statisticalConclusionComputed"])

    def test_each_seven_field_drift_rejected_without_builder_call(self):
        for field in gate.IDENTITY:
            changed = copy.deepcopy(self.keys[0])
            changed[field] = ("RETRY_DISPATCH_LAG" if field == "claimMetric" else "UNREGISTERED")
            with self.subTest(field=field), patch.object(gate.legacy, "build_block_from_ledgers") as child:
                self.build(changed, False); child.assert_not_called()
        row = self.build()["row"]
        for field in gate.IDENTITY:
            changed = copy.deepcopy(row)
            changed["plannedKey"][field] = ("RETRY_DISPATCH_LAG" if field == "claimMetric" else "UNREGISTERED")
            self.aggregate([changed], False)

    def test_duplicates_extras_and_missing_identity_never_publish_partial_evaluation(self):
        row = self.build()["row"]
        self.aggregate([row,row], False)
        changed = copy.deepcopy(row); changed["extra"] = False
        self.aggregate([changed], False)
        changed = copy.deepcopy(row); del changed["plannedKey"]["faultStratumId"]
        self.aggregate([changed], False)
        changed = copy.deepcopy(row); changed["result"] = "MISSING_EVIDENCE"
        self.aggregate([changed], False)
        # Missing evidence is represented by the planned denominator, not a fake executor row.
        self.aggregate(None, False)
        self.aggregate([], False, b'[{"duplicate":0,"duplicate":1}]')
        self.aggregate([], False, b'\xff')
        self.aggregate([], False, b'[9007199254740992]')
        self.aggregate([], False, b'[1.0]')

    def test_all_dependency_pins_fail_before_builder_and_source_gate_is_mandatory(self):
        original = Path.read_bytes
        for relative in gate.PINS:
            target = (gate.ROOT / relative).resolve()
            def changed(path, target=target):
                raw = original(path)
                return raw + b" " if path.resolve() == target else raw
            with self.subTest(pin=relative), patch.object(Path,"read_bytes",changed), \
                    patch.object(gate.legacy,"build_block_from_ledgers") as child:
                self.build(want=False); child.assert_not_called()
        original_sources = self.sources
        self.sources = None; self.build(want=False)
        self.sources = dict(original_sources)
        self.sources[next(iter(self.sources))] += b" "
        self.build(want=False)
        self.sources = original_sources
        self.prereg += b" "; self.build(want=False)

    def test_builder_diagnostics_missing_raised_stripped_and_wrong_identity_rejected(self):
        good = self.build()["row"]
        baseline = gate._parse(base64.b64decode(good["builderResultBase64"]), "baseline")
        mutations = []
        bad = copy.deepcopy(baseline); del bad["claimInputSha256"]; mutations.append(bad)
        claim = copy.deepcopy(json.loads(self.registry)["claims"][0])
        del claim["stratumId"]; del claim["faultStratumId"]
        bad = copy.deepcopy(baseline); bad["claimInputSha256"] = gate.sha(gate.encode(claim)); mutations.append(bad)
        for field,value in (("evaluable",False),("hostEvidenceQualified",True),
                ("rawEventContentCrossChecked",False),("claimRegistrySha256",gate.sha(self.registry))):
            bad=copy.deepcopy(baseline); bad[field]=value; mutations.append(bad)
        for layer in ("operationReduction","endpointJoin"):
            bad=copy.deepcopy(baseline); bad[layer]["evaluable"]=False; mutations.append(bad)
        bad=copy.deepcopy(baseline); bad["manifestVerification"]["sourcePackageBindingIndependentlyResolved"]=True; mutations.append(bad)
        bad=copy.deepcopy(baseline); bad["blockRecord"]["runtimeStratumId"]="OTHER"; mutations.append(bad)
        bad=copy.deepcopy(baseline); bad["blockRecord"]["unregistered"]=False; mutations.append(bad)
        bad=copy.deepcopy(baseline); bad["blockEvaluation"]["claimPass"]=1; mutations.append(bad)
        bad=copy.deepcopy(baseline); bad["manifestVerification"]["manifestSha256"]="0"*64; mutations.append(bad)
        bad=copy.deepcopy(baseline); bad["blockRecord"]["logicalOperationId"]="OTHER"; mutations.append(bad)
        for bad in mutations:
            with patch.object(gate.legacy,"build_block_from_ledgers",return_value=bad):
                self.build(want=False)

    def test_row_raw_diagnostic_hash_verdict_source_and_promotions_fail_closed(self):
        row = self.build()["row"]
        for field in ("claimInputSha256","sourceScheduleSha256","sourceRegistrySha256",
                "sourcePlanSha256","sourceBuilderSha256","builderResultSha256"):
            bad=copy.deepcopy(row); bad[field]="0"*64; self.aggregate([bad],False)
        for field in gate.FALSE_GATES:
            bad=copy.deepcopy(row); bad[field]=True; self.aggregate([bad],False)
        bad=copy.deepcopy(row); bad["result"]="SYNTHETIC_FAIL"; self.aggregate([bad],False)
        child=gate._parse(base64.b64decode(row["builderResultBase64"]),"child")
        child["blockEvaluation"]["hostEvidenceQualified"]=True
        raw=gate.encode(child); bad=copy.deepcopy(row)
        bad["builderResultBase64"]=base64.b64encode(raw).decode("ascii")
        bad["builderResultSha256"]=gate.sha(raw)
        self.aggregate([bad],False)
        bad=copy.deepcopy(row); bad["builderResultBase64"]=row["builderResultBase64"]+" "
        self.aggregate([bad],False)
        child=gate._parse(base64.b64decode(row["builderResultBase64"]),"child")
        child["blockRecord"]["unregistered"]=False
        raw=gate.encode(child); bad=copy.deepcopy(row)
        bad["builderResultBase64"]=base64.b64encode(raw).decode("ascii")
        bad["builderResultSha256"]=gate.sha(raw)
        self.aggregate([bad],False)

    def test_private_source_snapshot_used_for_final_chain_and_remote_root_rejected(self):
        row=self.build()["row"]
        original_check=gate._check_child
        path=next(iter(self.sources))
        original=self.sources[path]
        def mutate_after_context(child,claim,key):
            self.sources[path]=original+b" changed after private capture"
            return original_check(child,claim,key)
        with patch.object(gate,"_check_child",side_effect=mutate_after_context):
            self.aggregate([row])
        self.aggregate([row],False)
        self.sources[path]=original
        with patch.object(gate.legacy,"build_block_from_ledgers") as child:
            result=gate.build_execution_row_bytes(self.schedule,self.registry,self.plan,
                gate.encode(self.keys[0]),gate.sha(self.registry),gate.sha(self.plan),
                r"\\\\not-an-endpoint\share",self.old.manifest_sha,"client.jsonl","server.jsonl",
                old_fixture.OP_ID,self.sources,self.prereg)
            self.assertFalse(result["valid"]); child.assert_not_called()

    def test_external_registry_and_plan_pin_and_complete_schema_chain_required(self):
        good_args=[self.schedule,self.registry,self.plan,gate.encode([]),gate.sha(self.registry),
                   gate.sha(self.plan),self.sources,self.prereg]
        for index in (4,5):
            bad=list(good_args); bad[index]="0"*64
            self.assertFalse(gate.aggregate_execution_rows_bytes(*bad)["valid"])
        for index in (0,1,2):
            data=json.loads(good_args[index])
            data["unregistered"]=False
            bad=list(good_args); bad[index]=gate.chain.encode(data)
            if index==1: bad[4]=gate.sha(bad[1])
            if index==2: bad[5]=gate.sha(bad[2])
            self.assertFalse(gate.aggregate_execution_rows_bytes(*bad)["valid"])

    def test_actual_node_audits_generated_evaluation_and_rejects_identity_and_promotion(self):
        # Node independently checks the generated identity chain, NOT ledger timing execution.
        script=gate.ROOT.parent / "rdinp-v3b0-d7-registry-v3-candidate/verify_identity_chain_v3_node.js"
        self.assertEqual("467547df580707ee394a109754e52c001e97d97603d4ca3389066fb751f2a172",
                         gate.sha(script.read_bytes()))
        node=shutil.which("node")
        self.assertIsNotNone(node, "Node is required; no single-runtime fallback")
        result=self.aggregate([self.build(self.keys[i])["row"] for i in (0,2)])
        payload={name+"Base64":base64.b64encode(raw).decode("ascii") for name,raw in
                 (("schedule",self.schedule),("registry",self.registry),
                  ("plan",self.plan),("evaluation",result["evaluationRaw"]))}
        payload["sourceInputsBase64"]={path:base64.b64encode(raw).decode("ascii")
                                     for path,raw in self.sources.items()}
        payload["preregistrationBase64"]=base64.b64encode(self.prereg).decode("ascii")
        env=dict(os.environ); env.pop("NODE_OPTIONS",None)
        def check(data, want):
            run=subprocess.run([node,str(script)],input=json.dumps(data),capture_output=True,
                               text=True,timeout=10,env=env,shell=False)
            self.assertEqual(0 if want else 1,run.returncode,run.stderr+run.stdout)
            self.assertEqual("",run.stderr)
            audit=json.loads(run.stdout)
            self.assertIs(audit["identityCompatible"],want)
            self.assertIs(audit["allPinnedSchemasValidated"],want)
            self.assertFalse(audit["freezeReady"]); self.assertFalse(audit["hostQualified"])
            self.assertEqual(gate.QUALIFICATION,audit["qualificationStatus"])
            if want:
                self.assertEqual(list(gate.IDENTITY),audit["identityFields"])
                for field in ("expectedKeys","plannedKeys","observedKeys"):
                    self.assertEqual(4,audit[field])
                self.assertTrue(audit["sourceInputBytesVerified"])
                self.assertTrue(audit["preregistrationBytesVerified"])
            else:
                self.assertTrue(audit["errors"])
        check(payload,True)
        for field in ("faultStratumId","qualified"):
            evaluation=copy.deepcopy(result["evaluation"])
            if field=="qualified": evaluation[field]=True
            else: evaluation["entries"][0][field]="UNREGISTERED"
            bad=copy.deepcopy(payload)
            bad["evaluationBase64"]=base64.b64encode(gate.chain.encode(evaluation)).decode("ascii")
            check(bad,False)


if __name__ == "__main__":
    unittest.main()
