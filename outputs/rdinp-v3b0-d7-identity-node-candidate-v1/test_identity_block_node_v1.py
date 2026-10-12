"""Independent Node raw/block comparisons only; no old suite or endpoint run."""
import base64
import copy
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/"rdinp-v3b0-d7-identity-block-candidate-v1"))
import test_d7_identity_block_v1 as fixture
import d7_identity_block_v1 as py
raw_fixture=fixture.raw_fixture
gate=py.gate
NODE=shutil.which("node")
SCRIPT=ROOT/"build_identity_block_node_v1.js"

def b64(raw):return base64.b64encode(raw).decode("ascii")

class IndependentNodeBlockV1Tests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(NODE,"Actual Node runtime required; no skip/fallback")
        self.f=fixture.D7IdentityBlockV1Tests(methodName="runTest")
        self.f.setUp();self.addCleanup(self.f.doCleanups)

    def payload(self,compare=True):
        f=self.f;c=f.ctx
        client=raw_fixture.encode_rows(f.client);server=raw_fixture.encode_rows(f.server)
        result={"scheduleBase64":b64(c.schedule),"registryBase64":b64(c.registry),
            "planBase64":b64(c.plan),"identityBase64":b64(gate.encode(f.key)),
            "clientBase64":b64(client),"serverBase64":b64(server),
            "preregistrationBase64":b64(c.prereg),
            "sourceInputsBase64":{p:b64(r) for p,r in c.sources.items()},
            "expectedRegistrySha256":gate.sha(c.registry),"expectedPlanSha256":gate.sha(c.plan),
            "expectedClientSha256":gate.sha(client),"expectedServerSha256":gate.sha(server),
            "logicalOperationId":f.operation_id}
        if compare:
            reference=f.build()
            result.update(expectedBlockBase64=b64(reference["blockRaw"]),
                          expectedBlockSha256=reference["blockSha256"])
        return result

    def node(self,payload,want=True,missing=False,raw=None):
        p=subprocess.run([NODE,str(SCRIPT)],input=gate.encode(payload) if raw is None else raw,
            capture_output=True,timeout=60)
        self.assertEqual(0 if want else 1,p.returncode,p.stderr.decode("utf8","replace"))
        result=json.loads(p.stdout)
        self.assertIs(result["valid"],want,result["errors"])
        self.assertIs(result["missingEvidence"],missing)
        self.assertFalse(result["pythonChildUsed"])
        for field in py.FALSE_FIELDS:self.assertIs(result[field],False)
        if want:
            block=result["block"];actual=base64.b64decode(result["blockRawBase64"],validate=True)
            self.assertEqual(gate.encode(block),actual)
            self.assertEqual(gate.sha(actual),result["blockSha256"])
            for field in py.FALSE_FIELDS:self.assertIs(block[field],False)
            if "expectedBlockBase64" in payload:
                self.assertTrue(result["independentBlockBytesCompared"])
                self.assertEqual(payload["expectedBlockBase64"],result["blockRawBase64"])
        else:
            for key in ("block","blockRawBase64","blockSha256"):self.assertNotIn(key,result)
        return result

    def both_invalid(self,missing=False):
        p=self.payload(False)
        self.f.build(False)
        return self.node(p,False,missing)

    def test_exact_new_block_bytes_equal_and_optional_rebuild(self):
        p=self.payload();out=self.node(p)
        self.assertEqual("SYNTHETIC_PASS",out["block"]["result"])
        self.assertEqual("100000",out["block"]["metrics"]["observedRetryDispatchLagNs"])
        self.assertEqual("70000000",out["block"]["metrics"]["observedSuccessfulResponseLatencyNs"])
        for k in ("expectedBlockBase64","expectedBlockSha256"):del p[k]
        other=self.node(p);self.assertFalse(other["independentBlockBytesCompared"])
        self.assertEqual(out["blockRawBase64"],other["blockRawBase64"])

    def test_bigint_nanoseconds_and_one_ns_cap_delta_not_float_rounded(self):
        for r in self.f.client:
            for k in py.raw_gate.NS_FIELDS:
                if r[k] is not None:r[k]=str(int(r[k])+10**18)
        block=self.node(self.payload())["block"]
        self.assertEqual("1000000000720001000",block["operationDeadlineMonoNs"])
        self.f.client[2]["sendtoReturnMonoNs"]=str(int(self.f.client[2]["sendtoReturnMonoNs"])+1)
        self.f.client[2]["eventMonoNs"]=self.f.client[2]["sendtoReturnMonoNs"]
        for r in self.f.client[3:]:
            for k in ("recvfromReturnMonoNs","semanticDecisionMonoNs","eventMonoNs"):
                if r[k] is not None:r[k]=str(int(r[k])+1)
        block=self.node(self.payload())["block"]
        self.assertEqual(["D_CAP"],block["violations"])

    def test_rmax_equality_delta_and_strict_semantic_deadline(self):
        baseline=copy.deepcopy(self.f.client)
        for latency,violations in ((70000000,[]),(70000001,["RMAX_CAP"]),
                                  (80000000,["RESPONSE_SEMANTIC_CUTOFF","RMAX_CAP"])):
            self.f.client=copy.deepcopy(baseline)
            decision=int(self.f.client[2]["sendtoReturnMonoNs"])+latency
            self.f.client[3].update(semanticDecisionMonoNs=str(decision),
                recvfromReturnMonoNs=str(decision-1),eventMonoNs=str(decision))
            self.f.client[4]["eventMonoNs"]=str(decision+1)
            with self.subTest(latency=latency):
                self.assertEqual(sorted(violations),self.node(self.payload())["block"]["violations"])

    def test_min_retry_failed_and_late_terminal_scope(self):
        registry=json.loads(self.f.ctx.registry);registry["claims"][0]["minimumRetryTransitions"]=2
        self.f.ctx.registry=gate.encode(registry);self.f.rebind()
        self.assertIn("MIN_RETRY_TRANSITIONS",self.node(self.payload())["block"]["violations"])
        self.f.client[3]["accepted"]=False
        self.f.client[4].update(terminalState="FAILED",terminalSemantic="SYNTHETIC_FAILED")
        block=self.node(self.payload())["block"]
        self.assertIn("TERMINAL_FAILED",block["violations"])
        self.assertIsNone(block["acceptedResponse"])
        registry["claims"][0]["minimumRetryTransitions"]=1
        self.f.ctx.registry=gate.encode(registry);self.f.rebind()
        self.f.client[3]["accepted"]=True
        self.f.client[4].update(terminalState="COMPLETED",terminalSemantic="RESPONSE_ACCEPTED",eventMonoNs="1000000000")
        block=self.node(self.payload())["block"]
        self.assertEqual("SYNTHETIC_PASS",block["result"])
        self.assertFalse(block["d11LatchPolicyQualified"])

    def test_tampered_candidate_metrics_events_sources_and_flags_not_trusted(self):
        original=self.payload();block=json.loads(base64.b64decode(original["expectedBlockBase64"]))
        for field in ("metrics","sourceEventIds","sourceBindings","hostEvidenceQualified","extra"):
            changed=copy.deepcopy(block)
            if field=="metrics":changed[field]["observedRetryDispatchLagNs"]="99999"
            elif field=="sourceEventIds":changed[field]["CLIENT"][0]="0:"+("0"*64)
            elif field=="sourceBindings":changed[field]["clientLedgerSha256"]="0"*64
            elif field=="hostEvidenceQualified":changed[field]=True
            else:changed[field]=False
            p=copy.deepcopy(original);raw=gate.encode(changed)
            p.update(expectedBlockBase64=b64(raw),expectedBlockSha256=gate.sha(raw))
            with self.subTest(field=field):self.node(p,False)
        p=copy.deepcopy(original);p["expectedBlockSha256"]="0"*64;self.node(p,False)
        p=copy.deepcopy(original)
        raw=base64.b64decode(p["expectedBlockBase64"])+b" "
        p.update(expectedBlockBase64=b64(raw),expectedBlockSha256=gate.sha(raw));self.node(p,False)

    def test_all_seven_rehashed_identity_drifts_and_source_sha_drifts(self):
        baseline=copy.deepcopy(self.f.client)
        for field in gate.IDENTITY:
            self.f.client=copy.deepcopy(baseline)
            for r in self.f.client:r[field]="RETRY_DISPATCH_LAG" if field=="claimMetric" else "UNREGISTERED"
            with self.subTest(field=field):self.both_invalid()
        for field in self.f.raw.source:
            self.f.client=copy.deepcopy(baseline)
            for r in self.f.client:r[field]="0"*64
            with self.subTest(source=field):self.both_invalid()

    def test_missing_pairs_duplicates_and_marker_text_classification(self):
        original=copy.deepcopy(self.f.server);self.f.server.pop(0)
        self.both_invalid(True)
        self.f.server=copy.deepcopy(original);self.f.client.insert(1,copy.deepcopy(self.f.client[0]))
        self.both_invalid()
        self.f.client.pop(1);self.f.client[0]["schemaVersion"]="UNMATCHED_RECORDS_CAUSE_UNKNOWN"
        self.both_invalid()

    def test_response_payload_size_reference_family_and_local_causality(self):
        baseline=copy.deepcopy(self.f.server)
        for field,value,missing in (("payloadBytes",221,True),("responseToAttempt",9,True),
                                    ("messageType","UNKNOWN_FAMILY",False),("requestPayloadSha256","d"*64,True)):
            self.f.server=copy.deepcopy(baseline);self.f.server[2][field]=value
            with self.subTest(field=field):self.both_invalid(missing)
        self.f.server=copy.deepcopy(baseline);response=self.f.server.pop(2)
        response.update(eventMonoNs="1",sendtoCallStartMonoNs="0",sendtoReturnMonoNs="1")
        self.f.server.insert(0,response);self.both_invalid()

    def test_retry_rto_and_terminal_contracts(self):
        baseline=copy.deepcopy(self.f.client)
        self.f.client.pop(1);self.both_invalid()
        self.f.client=copy.deepcopy(baseline);self.f.client[1]["timeoutDeadlineMonoNs"]="80001001";self.both_invalid()
        self.f.client=copy.deepcopy(baseline);self.f.client[3]["accepted"]=False;self.both_invalid()
        self.f.client=copy.deepcopy(baseline);self.f.client[4]["eventMonoNs"]="1";self.both_invalid()
        self.f.client=copy.deepcopy(baseline);p=self.payload(False);p["logicalOperationId"]="OTHER";self.node(p,False)

    def test_raw_hash_canonical_json_utf8_duplicate_and_numbers_fail_closed(self):
        p=self.payload(False);original=base64.b64decode(p["clientBase64"])
        lines=original.splitlines()
        bads=[original.replace(b'"recordIndex":0',b'"recordIndex":1',1),
              original.replace(b'"recordIndex":0',b'"recordIndex":0.0',1),
              original.replace(b'"recordIndex":0',b'"recordIndex":9007199254740992',1),
              lines[0].replace(b'"recordIndex":0',b'"recordIndex":0,"recordIndex":0')+b"\n"+b"\n".join(lines[1:])+b"\n",
              original.replace(b'"recordIndex":0',b'"recordIndex": 0',1),
              original.replace(b"\n",b"\r\n"),b"\xef\xbb\xbf"+original,original[:-1],b"\xff"+original,
              original.replace(b'"logicalOperationId":',b'"logicalOperationId":"\\ud800","unused":',1)]
        for raw in bads:
            changed=copy.deepcopy(p);changed.update(clientBase64=b64(raw),expectedClientSha256=gate.sha(raw))
            with self.subTest(prefix=raw[:25]):self.node(changed,False)
        transport=gate.encode(p)
        self.node(p,False,raw=transport[:-1]+b',"logicalOperationId":"DUPLICATE"}')
        self.node(p,False,raw=b"\xff"+transport)

    def test_context_external_digest_sources_prereg_closed_transport_and_promotions(self):
        original=self.payload(False)
        for field in ("expectedRegistrySha256","expectedPlanSha256","expectedClientSha256","expectedServerSha256"):
            p=copy.deepcopy(original);p[field]="0"*64;self.node(p,False)
        for field in ("logicalOperationId","sourceInputsBase64","expectedClientSha256"):
            p=copy.deepcopy(original);del p[field];self.node(p,False)
        p=copy.deepcopy(original);p["hostEvidenceQualified"]=False;self.node(p,False)
        p=copy.deepcopy(original);p["expectedBlockSha256"]="0"*64;self.node(p,False)
        p=copy.deepcopy(original);p["clientBase64"]+="\n";self.node(p,False)
        p=copy.deepcopy(original);p["preregistrationBase64"]=b64(self.f.ctx.prereg+b" ");self.node(p,False)
        p=copy.deepcopy(original);key=next(iter(p["sourceInputsBase64"]))
        p["sourceInputsBase64"][key]=b64(self.f.ctx.sources[key]+b" ");self.node(p,False)
        p=copy.deepcopy(original);registry=json.loads(self.f.ctx.registry);registry["approved"]=True
        raw=gate.encode(registry);p.update(registryBase64=b64(raw),expectedRegistrySha256=gate.sha(raw));self.node(p,False)

    def test_cross_endpoint_context_and_local_clock_rejections(self):
        original=copy.deepcopy(self.f.server)
        for field,value in (("studyRunId","OTHER"),("attemptOrdinal",2),("logicalOperationId","OTHER"),("initiator","SERVER")):
            self.f.server=copy.deepcopy(original)
            for row in self.f.server:row[field]=value
            with self.subTest(field=field):self.both_invalid()
        self.f.server=copy.deepcopy(original)
        for row in self.f.server:row["localClockDomainId"]=self.f.client[0]["localClockDomainId"]
        self.both_invalid()
        self.f.server=copy.deepcopy(original);self.f.server[0]["localClockDomainId"]="OTHER";self.both_invalid()

    def test_registered_caps_and_margin_must_match_fixed_profile(self):
        baseline=self.f.ctx.registry
        for field in ("rtoNs","maxRetryDispatchLagNs","maxSuccessfulResponseLatencyNs","strictA9MarginNs"):
            registry=json.loads(baseline);registry["claims"][0][field]=str(int(registry["claims"][0][field])+1)
            self.f.ctx.registry=gate.encode(registry);self.f.rebind()
            with self.subTest(field=field):self.both_invalid()

    def test_explicit_inventory_server_direction_is_independent(self):
        schedule=json.loads(self.f.ctx.schedule)
        for c in schedule["claims"]:c["operationClassId"]="transfer_chunk"
        self.f.ctx.schedule=gate.encode(schedule)
        registry=json.loads(self.f.ctx.registry);registry["sourceD7ScheduleSha256"]=gate.sha(self.f.ctx.schedule)
        for c in registry["claims"]:c.update(operationClassId="transfer_chunk",initiator="SERVER")
        self.f.ctx.registry=gate.encode(registry);self.f.client,self.f.server=self.f.server,self.f.client
        for role,rows in (("CLIENT",self.f.client),("SERVER",self.f.server)):
            for row in rows:
                row.update(endpointRole=role,initiator="SERVER",localClockDomainId=role+"-MONOTONIC")
                if row["messageType"]=="B0_PROBE_REQUEST":row["messageType"]="B0_TRANSFER_CHUNK"
                elif row["messageType"]=="B0_PROBE_RESPONSE":row["messageType"]="B0_TRANSFER_CHUNK_ACK"
        self.f.rebind();block=self.node(self.payload())["block"]
        self.assertEqual("SERVER",block["operationContext"]["initiator"])

    def test_all_twelve_inventory_families_are_explicit_synthetic_mappings(self):
        original_schedule=self.f.ctx.schedule;original_registry=self.f.ctx.registry
        original_client=copy.deepcopy(self.f.client);original_server=copy.deepcopy(self.f.server)
        inventory=json.loads(gate.legacy.INVENTORY_PATH.read_bytes())
        self.assertEqual(12,len(inventory["operationFamilies"]))
        for family in inventory["operationFamilies"]:
            role="CLIENT" if family["initiator"]=="client_to_server" else "SERVER"
            schedule=json.loads(original_schedule)
            for c in schedule["claims"]:c["operationClassId"]=family["operationClassId"]
            self.f.ctx.schedule=gate.encode(schedule)
            registry=json.loads(original_registry);registry["sourceD7ScheduleSha256"]=gate.sha(self.f.ctx.schedule)
            for c in registry["claims"]:c.update(operationClassId=family["operationClassId"],initiator=role)
            self.f.ctx.registry=gate.encode(registry)
            ini=copy.deepcopy(original_client);peer=copy.deepcopy(original_server)
            self.f.client,self.f.server=(ini,peer) if role=="CLIENT" else (peer,ini)
            for endpoint,rows in (("CLIENT",self.f.client),("SERVER",self.f.server)):
                for row in rows:
                    row.update(endpointRole=endpoint,initiator=role,localClockDomainId=endpoint+"-MONOTONIC")
                    if row["messageType"]=="B0_PROBE_REQUEST":row["messageType"]=family["requestType"]
                    elif row["messageType"]=="B0_PROBE_RESPONSE":row["messageType"]=family["responseType"]
            self.f.rebind()
            with self.subTest(operation=family["operationClassId"]):
                block=self.node(self.payload())["block"]
                self.assertEqual(family["operationClassId"],block["plannedKey"]["operationClassId"])
                self.assertEqual(role,block["operationContext"]["initiator"])

    def test_exact_node_dependency_pin_drift_controls(self):
        # Actual Node module and block implementation; only source-byte reads are
        # intercepted for nine negative controls, not simulated network executions.
        program="""const fs=require('node:fs'),path=require('node:path');
const m=require(process.argv[1]),input=JSON.parse(fs.readFileSync(0,'utf8')),original=fs.readFileSync;
const out=[];for(const rel of Object.keys(m.PINS)){
 const target=path.resolve(path.dirname(process.argv[1]),rel);
 fs.readFileSync=function(p,...args){const v=original.call(fs,p,...args);
 return path.resolve(String(p))===target?Buffer.concat([v,Buffer.from(' ')]):v;};
 try{out.push(m.run(input));}finally{fs.readFileSync=original;}}
 process.stdout.write(JSON.stringify(out));"""
        p=subprocess.run([NODE,"-e",program,str(SCRIPT)],input=gate.encode(self.payload(False)),
                         capture_output=True,timeout=60)
        self.assertEqual(0,p.returncode,p.stderr.decode())
        out=json.loads(p.stdout);self.assertEqual(9,len(out))
        for r in out:
            self.assertFalse(r["valid"]);self.assertIn("pin drift",r["errors"][0])
            self.assertNotIn("block",r)

    def test_reviewed_schema_subset_else_null_oneof_and_unknown_keywords(self):
        program="""const u=require(process.argv[1]);let count=0;
function bad(f){let rejected=false;try{f();}catch(_){rejected=true;}if(!rejected)throw Error('not rejected');count++;}
const schema={type:'object',required:['v','result'],additionalProperties:false,properties:{
 v:{type:['integer','null'],minimum:1,maximum:9},result:{type:'string'}},allOf:[
 {if:{properties:{v:{const:null}}},then:{properties:{result:{const:'NULL'}}},
 else:{properties:{result:{const:'NUMBER'}}}}]};
u.schemaCheck(schema);u.validate({v:null,result:'NULL'},schema);count++;
u.validate({v:9,result:'NUMBER'},schema);count++;
bad(()=>u.validate({v:null,result:'NUMBER'},schema));bad(()=>u.validate({v:10,result:'NUMBER'},schema));
bad(()=>u.validate({v:1,result:'NULL'},schema));bad(()=>u.validate({v:1,result:'NUMBER',extra:true},schema));
bad(()=>u.validate([1],{maxItems:0}));bad(()=>u.validate(null,{oneOf:[{type:'null'},{const:null}]}));
bad(()=>u.schemaCheck({not:{const:true}}));bad(()=>u.parse(Buffer.from('{"x":1,"x":2}'),'dup'));
bad(()=>u.parse(Buffer.from('{"x":1.0}'),'float'));bad(()=>u.parse(Buffer.from('{"x":9007199254740992}'),'unsafe'));
bad(()=>u.parse(Buffer.from('7b2278223a225c7564383030227d','hex'),'surrogate'));
process.stdout.write(JSON.stringify({checks:count}));"""
        p=subprocess.run([NODE,"-e",program,str(ROOT/"strict_json_schema_v1.js")],capture_output=True,timeout=60)
        self.assertEqual(0,p.returncode,p.stderr.decode());self.assertEqual(13,json.loads(p.stdout)["checks"])

if __name__=="__main__":unittest.main()

