"""Scoped synthetic raw-input-bound evaluation tests. No old suite or endpoints."""
import base64
import copy
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch
from jsonschema import Draft202012Validator
import aggregate_raw_bundles_v1 as agg
import test_d7_identity_block_v1 as fixture

gate=agg.gate
ROOT=Path(__file__).resolve().parent
NODE=shutil.which("node")
SCRIPT=ROOT/"aggregate_raw_bundles_node_v1.js"
b64=lambda b:base64.b64encode(b).decode("ascii")

class RawBoundEvaluationV1Tests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(NODE,"Actual local Node required; no skip/fallback")
        self.f=fixture.D7IdentityBlockV1Tests(methodName="runTest");self.f.setUp()
        self.addCleanup(self.f.doCleanups);self.ctx=self.f.ctx

    def bundle(self,index=0,record=True):
        key=json.loads(self.ctx.plan)["keys"][index];self.f.key=copy.deepcopy(key)
        claim=next(c for c in json.loads(self.ctx.registry)["claims"] if c["claimId"]==key["claimId"])
        source={"sourceScheduleSha256":gate.sha(self.ctx.schedule),"sourceRegistrySha256":gate.sha(self.ctx.registry),
                "sourcePlanSha256":gate.sha(self.ctx.plan),"claimInputSha256":gate.sha(gate.encode(claim))}
        for r in self.f.client+self.f.server:r.update(key);r.update(source)
        client=fixture.raw_fixture.encode_rows(self.f.client);server=fixture.raw_fixture.encode_rows(self.f.server)
        raw=None if not record else self.f.build()["blockRaw"]
        return dict(plannedKey=copy.deepcopy(key),logicalOperationId=self.f.operation_id,
            clientLedgerBase64=b64(client),serverLedgerBase64=b64(server),
            expectedClientSha256=gate.sha(client),expectedServerSha256=gate.sha(server),
            recordedBlockBase64=None if raw is None else b64(raw),
            recordedBlockSha256=None if raw is None else gate.sha(raw))

    def payload(self,bundles,raw=None):
        raw=gate.encode(bundles) if raw is None else raw
        return dict(scheduleBase64=b64(self.ctx.schedule),registryBase64=b64(self.ctx.registry),planBase64=b64(self.ctx.plan),
            inputBundlesBase64=b64(raw),preregistrationBase64=b64(self.ctx.prereg),
            expectedRegistrySha256=gate.sha(self.ctx.registry),expectedPlanSha256=gate.sha(self.ctx.plan),
            expectedInputBundlesSha256=gate.sha(raw),sourceInputsBase64={p:b64(r) for p,r in self.ctx.sources.items()})

    def aggregate(self,bundles,want=True,raw=None,expected=None,sources=None):
        raw=gate.encode(bundles) if raw is None else raw
        r=agg.aggregate_input_bundles_bytes(self.ctx.schedule,self.ctx.registry,self.ctx.plan,raw,
            gate.sha(self.ctx.registry),gate.sha(self.ctx.plan),gate.sha(raw) if expected is None else expected,
            self.ctx.sources if sources is None else sources,self.ctx.prereg)
        self.assertIs(r["valid"],want,r["errors"])
        for f in agg.FALSE:self.assertIs(r[f],False)
        if want:
            e=r["evaluation"];self.assertEqual(gate.encode(e),r["evaluationRaw"])
            self.assertEqual(gate.sha(r["evaluationRaw"]),r["evaluationSha256"])
            self.assertTrue(r["crossImplementationEvaluationBytesCompared"])
            self.assertEqual(r["evaluationSha256"],r["nodeEvaluationSha256"])
            self.assertEqual(e["plannedDenominator"],sum(e["resultCounts"].values()))
            self.assertEqual(e["plannedDenominator"],len(e["entries"]))
            for f in agg.FALSE:self.assertIs(e[f],False)
            schema=json.loads((ROOT/"raw-bound-evaluation-v1-candidate.schema.json").read_bytes())
            Draft202012Validator(schema).validate(e)
        else:
            for f in ("evaluation","evaluationRaw","evaluationSha256","nodeEvaluationSha256"):self.assertNotIn(f,r)
        return r

    def node(self,payload,want=True):
        p=subprocess.run([NODE,str(SCRIPT)],input=gate.encode(payload),capture_output=True,timeout=120)
        self.assertEqual(0 if want else 1,p.returncode,p.stderr.decode("utf8","replace"))
        r=json.loads(p.stdout);self.assertIs(r["valid"],want,r["errors"])
        for f in agg.FALSE:self.assertIs(r[f],False)
        self.assertFalse(r["pythonChildUsed"])
        if not want:
            for f in ("evaluation","evaluationRawBase64","evaluationSha256"):self.assertNotIn(f,r)
        return r

    def invalid(self,bundles,raw=None):
        self.aggregate(bundles,False,raw=raw);self.node(self.payload(bundles,raw),False)

    def test_two_distinct_source_strata_survive_shared_runtime_fault_with_missing_denominator(self):
        bundles=[self.bundle(0),self.bundle(2)]
        result=self.aggregate(bundles);e=result["evaluation"]
        self.assertEqual(4,e["plannedDenominator"])
        self.assertEqual({"SYNTHETIC_PASS":2,"SYNTHETIC_FAIL":0,"MISSING_EVIDENCE":2},e["resultCounts"])
        complete=[x for x in e["entries"] if x["evidenceState"]=="RECOMPUTED_BLOCK"]
        self.assertEqual({"S-A","S-B"},{x["plannedKey"]["stratumId"] for x in complete})
        self.assertEqual(1,len({x["plannedKey"]["runtimeStratumId"] for x in complete}))
        self.assertEqual(1,len({x["plannedKey"]["faultStratumId"] for x in complete}))
        self.assertNotEqual(complete[0]["recomputedBlockSha256"],complete[1]["recomputedBlockSha256"])
        self.assertEqual(4,result["identityCoverageAudit"]["observedKeys"])
        for row in complete:self.assertTrue(row["recordedBlockCompared"])

    def test_no_bundles_all_missing_and_no_recorded_block_recompute_is_not_missing(self):
        empty=self.aggregate([])["evaluation"]
        self.assertEqual(4,empty["resultCounts"]["MISSING_EVIDENCE"])
        self.assertTrue(all(x["evidenceState"]=="ABSENT_BUNDLE" for x in empty["entries"]))
        one=self.aggregate([self.bundle(record=False)])["evaluation"]
        row=next(x for x in one["entries"] if x["evidenceState"]=="RECOMPUTED_BLOCK")
        self.assertFalse(row["recordedBlockCompared"]);self.assertIsNone(row["recordedBlockSha256"])
        self.assertEqual(1,one["resultCounts"]["SYNTHETIC_PASS"])

    def test_input_order_or_whitespace_changes_exact_collection_pin_not_identity_slots(self):
        a,b=self.bundle(0),self.bundle(2)
        first=self.aggregate([a,b])["evaluation"];second=self.aggregate([b,a])["evaluation"]
        self.assertEqual(first["entries"],second["entries"])
        self.assertNotEqual(first["sourceBindings"]["inputBundlesSha256"],second["sourceBindings"]["inputBundlesSha256"])
        raw=gate.encode([a,b])+b" "
        third=self.aggregate([a,b],raw=raw)["evaluation"]
        self.assertEqual(first["entries"],third["entries"])
        self.assertNotEqual(first["sourceBindings"]["inputBundlesSha256"],third["sourceBindings"]["inputBundlesSha256"])

    def test_failed_semantic_metric_kept_as_failure_not_missing_or_denominator_drop(self):
        self.f.client[3]["accepted"]=False
        self.f.client[4].update(terminalState="FAILED",terminalSemantic="SYNTHETIC_FAILED")
        e=self.aggregate([self.bundle()])["evaluation"]
        self.assertEqual({"SYNTHETIC_PASS":0,"SYNTHETIC_FAIL":1,"MISSING_EVIDENCE":3},e["resultCounts"])
        self.assertEqual("RECOMPUTED_BLOCK",e["entries"][0]["evidenceState"])

    def test_typed_incomplete_pair_is_missing_without_loss_attribution(self):
        self.f.server.pop(0)
        e=self.aggregate([self.bundle(record=False)])["evaluation"]
        row=e["entries"][0]
        self.assertEqual("MISSING_EVIDENCE",row["result"])
        self.assertEqual("INCOMPLETE_ENDPOINT_RECORDS",row["evidenceState"])
        self.assertEqual("UNMATCHED_ENDPOINT_RECORDS_CAUSE_UNKNOWN",row["missingEvidenceCause"])
        self.assertIsNone(row["recomputedBlockSha256"]);self.assertIsNone(row["blockSourceBindings"])
        self.assertIsNotNone(row["canonicalInputBundleSha256"])
        self.assertEqual(4,e["resultCounts"]["MISSING_EVIDENCE"])

    def test_audited_incomplete_bundle_is_not_reported_as_recomputed(self):
        self.f.server.pop(0)
        r=self.aggregate([self.bundle(record=False)])
        self.assertTrue(r["allSubmittedBundlesAudited"])
        self.assertFalse(r["allSubmittedBundlesRecomputed"])
        self.assertEqual(0,r["completeBlockCount"])

    def test_separate_metric_identity_and_rmax_without_retry_remain_registered(self):
        original_schedule=self.ctx.schedule;original_registry=self.ctx.registry
        original_client=copy.deepcopy(self.f.client);original_server=copy.deepcopy(self.f.server)
        for source_metric,target_metric in (("D","RETRY_DISPATCH_LAG"),("RMAX","SUCCESSFUL_RESPONSE_LATENCY")):
            schedule=json.loads(original_schedule)
            for c in schedule["claims"]:c["metric"]=source_metric
            self.ctx.schedule=gate.encode(schedule)
            registry=json.loads(original_registry);registry["sourceD7ScheduleSha256"]=gate.sha(self.ctx.schedule)
            for c in registry["claims"]:
                c["claimMetric"]=target_metric
                if source_metric=="RMAX":c["minimumRetryTransitions"]=0
            self.ctx.registry=gate.encode(registry);self.f.rebind()
            self.f.client=copy.deepcopy(original_client);self.f.server=copy.deepcopy(original_server)
            if source_metric=="RMAX":
                response=self.f.client[3];request=self.f.client[0]
                response.update(responseToAttempt=1,requestPayloadSha256=request["payloadSha256"],
                    recvfromReturnMonoNs="70000999",semanticDecisionMonoNs="70001000",eventMonoNs="70001000")
                self.f.client[-1]["eventMonoNs"]="70001001"
                self.f.server[2].update(responseToAttempt=1,requestPayloadSha256=request["payloadSha256"])
                self.f.client=[request,response,self.f.client[-1]]
                self.f.server=[self.f.server[0],self.f.server[2],self.f.server[-1]]
            with self.subTest(metric=source_metric):
                e=self.aggregate([self.bundle()])["evaluation"]
                self.assertTrue(all(row["plannedKey"]["claimMetric"]==target_metric for row in e["entries"]))
                self.assertEqual(1,e["resultCounts"]["SYNTHETIC_PASS"])

    def test_late_terminal_semantic_pass_does_not_upgrade_evaluation_latch_gate(self):
        self.f.client[-1]["eventMonoNs"]="1000000000"
        e=self.aggregate([self.bundle()])["evaluation"]
        self.assertEqual(1,e["resultCounts"]["SYNTHETIC_PASS"])
        self.assertFalse(e["d11LatchPolicyQualified"])

    def test_mixed_complete_incomplete_and_absent_keep_every_planned_slot(self):
        complete=self.bundle(0)
        self.f.server.pop(0)
        incomplete=self.bundle(2,record=False)
        r=self.aggregate([incomplete,complete]);e=r["evaluation"]
        self.assertEqual(4,e["plannedDenominator"])
        self.assertEqual({"SYNTHETIC_PASS":1,"SYNTHETIC_FAIL":0,"MISSING_EVIDENCE":3},e["resultCounts"])
        self.assertEqual({"RECOMPUTED_BLOCK":1,"INCOMPLETE_ENDPOINT_RECORDS":1,"ABSENT_BUNDLE":2},
            {s:sum(row["evidenceState"]==s for row in e["entries"])
             for s in ("RECOMPUTED_BLOCK","INCOMPLETE_ENDPOINT_RECORDS","ABSENT_BUNDLE")})
        self.assertEqual(1,r["completeBlockCount"])
        self.assertTrue(r["allSubmittedBundlesAudited"])
        self.assertFalse(r["allSubmittedBundlesRecomputed"])

    def test_stale_recorded_block_on_incomplete_input_rejects_whole_aggregation(self):
        recorded=self.bundle()
        self.f.server.pop(0);bad=self.bundle(record=False)
        bad.update(recordedBlockBase64=recorded["recordedBlockBase64"],recordedBlockSha256=recorded["recordedBlockSha256"])
        self.invalid([bad])

    def test_unplanned_duplicate_and_cross_stratum_payload_reuse_rejected(self):
        first=self.bundle();self.invalid([first,copy.deepcopy(first)])
        bad=copy.deepcopy(first);bad["plannedKey"]["independentBlockId"]="UNPLANNED";self.invalid([bad])
        other=copy.deepcopy(first);other["plannedKey"]=json.loads(self.ctx.plan)["keys"][2]
        self.invalid([other]) # same runtime/fault but different source stratum/claim

    def test_recorded_block_tamper_digest_flags_or_noncanonical_bytes_rejected(self):
        good=self.bundle();original=json.loads(base64.b64decode(good["recordedBlockBase64"]))
        for field in ("metrics","plannedKey","sourceBindings","hostEvidenceQualified"):
            bad=copy.deepcopy(good);record=copy.deepcopy(original)
            if field=="metrics":record[field]["observedRetryDispatchLagNs"]="99999"
            elif field=="plannedKey":record[field]["faultStratumId"]="OTHER"
            elif field=="sourceBindings":record[field]["clientLedgerSha256"]="0"*64
            else:record[field]=True
            raw=gate.encode(record);bad.update(recordedBlockBase64=b64(raw),recordedBlockSha256=gate.sha(raw))
            with self.subTest(field=field):self.invalid([bad])
        bad=copy.deepcopy(good);bad["recordedBlockSha256"]="0"*64;self.invalid([bad])
        bad=copy.deepcopy(good);raw=base64.b64decode(bad["recordedBlockBase64"])+b" "
        bad.update(recordedBlockBase64=b64(raw),recordedBlockSha256=gate.sha(raw));self.invalid([bad])

    def test_bad_second_bundle_publishes_no_partial_evaluation(self):
        first=self.bundle(0);second=self.bundle(2);second["logicalOperationId"]="OTHER"
        with patch.object(agg,"_node") as node:
            self.aggregate([first,second],False);node.assert_not_called()
        self.node(self.payload([first,second]),False)

    def test_external_collection_ledger_base64_and_source_digest_contracts(self):
        good=self.bundle()
        self.aggregate([good],False,expected="0"*64)
        p=self.payload([good]);p["expectedInputBundlesSha256"]="0"*64;self.node(p,False)
        for field,value in (("expectedClientSha256","0"*64),("expectedServerSha256","0"*64),
                            ("clientLedgerBase64",good["clientLedgerBase64"]+"\n"),
                            ("recordedBlockSha256",None),("recordedBlockBase64",None)):
            bad=copy.deepcopy(good);bad[field]=value
            with self.subTest(field=field):self.invalid([bad])
        sources=dict(self.ctx.sources);key=next(iter(sources));sources[key]+=b" "
        self.aggregate([good],False,sources=sources)
        p=self.payload([good]);p["sourceInputsBase64"][key]=b64(sources[key]);self.node(p,False)

    def test_closed_bundle_schema_duplicate_fields_and_numeric_lexemes(self):
        good=self.bundle()
        bad=copy.deepcopy(good);bad["claimedResult"]="SYNTHETIC_PASS";self.invalid([bad])
        bad=copy.deepcopy(good);del bad["plannedKey"]["faultStratumId"];self.invalid([bad])
        raw=gate.encode([good])
        duplicate=raw.replace(b'"logicalOperationId":',b'"logicalOperationId":"DUPLICATE","logicalOperationId":',1)
        self.invalid([good],raw=duplicate)
        # Root float/non-array and invalid UTF-8 are parsed before child execution.
        for malformed in (b"1.0",b"9007199254740992",b"\xff"+raw,b"{}",b"[null]"):
            self.invalid([],raw=malformed)

    def test_output_schema_closes_missing_states_and_qualification(self):
        e=self.aggregate([])["evaluation"]
        schema=json.loads((ROOT/"raw-bound-evaluation-v1-candidate.schema.json").read_bytes())
        for mode in ("promote","claim_pass_without_bundle","missing_raw_pin","compared_without_block","extra"):
            changed=copy.deepcopy(e);row=changed["entries"][0]
            if mode=="promote":changed["statisticalConclusionComputed"]=True
            elif mode=="claim_pass_without_bundle":row["result"]="SYNTHETIC_PASS"
            elif mode=="missing_raw_pin":row["evidenceState"]="INCOMPLETE_ENDPOINT_RECORDS"
            elif mode=="compared_without_block":row["recordedBlockCompared"]=True
            else:row["extra"]=False
            with self.subTest(mode=mode):self.assertTrue(list(Draft202012Validator(schema).iter_errors(changed)))

    def test_source_mutation_after_capture_does_not_change_private_round_snapshot(self):
        good=self.bundle();key=next(iter(self.ctx.sources));original=self.ctx.sources[key]
        actual=agg.block.build_identity_block_bytes
        def mutate(*args):
            self.ctx.sources[key]=original+b" caller changed original map after capture"
            return actual(*args)
        with patch.object(agg.block,"build_identity_block_bytes",side_effect=mutate):
            self.aggregate([good])
        self.aggregate([good],False)

    def test_missing_raised_or_wrong_child_gates_are_not_trusted(self):
        good=self.bundle();actual=agg.block.build_identity_block_bytes
        for mode in ("missing","raised","block_bytes","scope"):
            def corrupt(*args,mode=mode):
                r=actual(*args)
                if mode=="missing":del r["hostEvidenceQualified"]
                elif mode=="raised":r["hostEvidenceQualified"]=True
                elif mode=="block_bytes":r["blockRaw"]+=b" "
                else:r["legacyProjectionUsed"]=True
                return r
            with self.subTest(mode=mode),patch.object(agg.block,"build_identity_block_bytes",side_effect=corrupt):
                self.aggregate([good],False)

    def test_actual_node_gate_byte_mismatch_and_no_runtime_cannot_publish(self):
        good=self.bundle();original=subprocess.run
        for mode in ("missing_gate","promote","evaluation_bytes","nonzero"):
            def corrupt(*args,mode=mode,**kw):
                r=original(*args,**kw);doc=json.loads(r.stdout)
                if mode=="missing_gate":del doc["identityCoverageCompared"]
                elif mode=="promote":doc["hostEvidenceQualified"]=True
                elif mode=="nonzero":r.returncode=1
                else:
                    doc["evaluation"]["entries"][0]["result"]="SYNTHETIC_FAIL"
                    raw=gate.encode(doc["evaluation"]);doc["evaluationRawBase64"]=b64(raw);doc["evaluationSha256"]=gate.sha(raw)
                r.stdout=gate.encode(doc);return r
            with self.subTest(mode=mode),patch.object(agg.subprocess,"run",side_effect=corrupt):
                self.aggregate([good],False)
        with patch.object(agg.shutil,"which",return_value=None):
            self.aggregate([good],False)

    def test_each_direct_python_dependency_pin_drift_before_context(self):
        original=Path.read_bytes
        for rel in agg.PINS:
            target=(ROOT/rel).resolve()
            def changed(p,target=target):
                raw=original(p);return raw+b" " if p.resolve()==target else raw
            with self.subTest(path=rel),patch.object(Path,"read_bytes",changed),patch.object(gate,"_context") as child:
                self.aggregate([],False);child.assert_not_called()

    def test_actual_node_direct_dependency_pin_drift_controls(self):
        program="""const fs=require('node:fs'),path=require('node:path'),m=require(process.argv[1]);
const input=JSON.parse(fs.readFileSync(0,'utf8')),original=fs.readFileSync,results=[];
for(const rel of Object.keys(m.PINS)){const target=path.resolve(path.dirname(process.argv[1]),rel);
fs.readFileSync=function(p,...args){const b=original.call(fs,p,...args);
return path.resolve(String(p))===target?Buffer.concat([b,Buffer.from(' ')]):b;};
try{results.push(m.run(input));}finally{fs.readFileSync=original;}}
process.stdout.write(JSON.stringify(results));"""
        r=subprocess.run([NODE,"-e",program,str(SCRIPT)],input=gate.encode(self.payload([])),capture_output=True,timeout=60)
        self.assertEqual(0,r.returncode,r.stderr.decode());rows=json.loads(r.stdout);self.assertEqual(6,len(rows))
        for row in rows:
            self.assertFalse(row["valid"]);self.assertNotIn("evaluation",row)
            self.assertIn("pin drift",row["errors"][0])

if __name__=="__main__":unittest.main()

