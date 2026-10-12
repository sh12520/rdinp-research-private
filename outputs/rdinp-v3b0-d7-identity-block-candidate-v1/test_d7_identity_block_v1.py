"""D7 raw-to-block tests use local synthetic bytes and temporary baseline fixtures."""
import copy
import json
import unittest
from pathlib import Path
from unittest.mock import patch
from jsonschema import Draft202012Validator

import d7_identity_block_v1 as block_gate
import test_d7_ledger_identity_v1 as raw_fixture

gate = block_gate.gate


class D7IdentityBlockV1Tests(unittest.TestCase):
    def setUp(self):
        self.raw = raw_fixture.D7LedgerIdentityV1Tests(methodName="runTest")
        self.raw.setUp(); self.addCleanup(self.raw.doCleanups)
        self.ctx=self.raw.ctx
        self.client=self.raw.client; self.server=self.raw.server
        self.key=self.raw.key
        self.operation_id=self.client[0]["logicalOperationId"]

    def build(self,want=True,client=None,server=None,operation=None):
        result=block_gate.build_identity_block_bytes(
            self.ctx.schedule,self.ctx.registry,self.ctx.plan,gate.encode(self.key),
            raw_fixture.encode_rows(self.client) if client is None else client,
            raw_fixture.encode_rows(self.server) if server is None else server,
            gate.sha(self.ctx.registry),gate.sha(self.ctx.plan),
            gate.sha(raw_fixture.encode_rows(self.client) if client is None else client),
            gate.sha(raw_fixture.encode_rows(self.server) if server is None else server),
            self.ctx.sources,self.ctx.prereg,self.operation_id if operation is None else operation)
        self.assertIs(result["valid"],want,result["errors"])
        for field in block_gate.FALSE_FIELDS:self.assertIs(result[field],False)
        if not want:
            for field in ("block","blockRaw","blockSha256"):self.assertNotIn(field,result)
        return result

    def rebind(self):
        self.ctx.plan=gate.chain.build_identity_chain(self.ctx.schedule,self.ctx.registry,
            source_inputs_raw=self.ctx.sources,preregistration_raw=self.ctx.prereg)["planRaw"]
        self.key=json.loads(self.ctx.plan)["keys"][0]
        claim=json.loads(self.ctx.registry)["claims"][0]
        bindings={"sourceScheduleSha256":gate.sha(self.ctx.schedule),
                  "sourceRegistrySha256":gate.sha(self.ctx.registry),
                  "sourcePlanSha256":gate.sha(self.ctx.plan),
                  "claimInputSha256":gate.sha(gate.encode(claim))}
        for row in self.client+self.server:row.update(self.key);row.update(bindings)

    def test_actual_new_raw_bytes_recompute_full_identity_and_new_event_ids(self):
        with patch.object(gate.legacy,"build_block_from_ledgers") as old:
            result=self.build();old.assert_not_called()
        block=result["block"]
        self.assertEqual(self.key,block["plannedKey"])
        self.assertFalse(result["legacyProjectionUsed"])
        self.assertFalse(result["oldProfileSchemaCompatible"])
        self.assertTrue(result["profileConsumptionSchemaValidated"])
        self.assertEqual(gate.sha(gate.legacy.PROFILE_SCHEMA_PATH.read_bytes()),
                         block["sourceBindings"]["timingProfileSourceSchemaSha256"])
        self.assertEqual(block_gate.PINS["semantic-profile-consumption-v1-candidate.schema.json"],
                         block["sourceBindings"]["profileConsumptionSchemaSha256"])
        self.assertEqual("SYNTHETIC_PASS",block["result"])
        self.assertEqual({"attemptCount":2,"observedRetryDispatchLagNs":"100000",
                         "observedSuccessfulResponseLatencyNs":"70000000"},block["metrics"])
        self.assertEqual("1000",block["operationStartMonoNs"])
        self.assertEqual("720001000",block["operationDeadlineMonoNs"])
        self.assertEqual(gate.sha(result["blockRaw"]),result["blockSha256"])
        for role,rows in (("CLIENT",self.client),("SERVER",self.server)):
            original=[json.loads(line) for line in raw_fixture.encode_rows(rows).splitlines()]
            self.assertEqual([block_gate._event_id(r) for r in original],block["sourceEventIds"][role])
        self.assertIn(block["acceptedResponse"]["initiatorEventId"],block["sourceEventIds"]["CLIENT"])
        self.assertIn(block["acceptedResponse"]["peerResponseEventId"],block["sourceEventIds"]["SERVER"])
        for field in block_gate.FALSE_FIELDS:self.assertIs(block[field],False)

    def test_existing_metric_definition_baseline_is_independently_equal(self):
        current=self.build()["block"]
        baseline=self.ctx.old.build()  # Actual old builder on independent old local temp bytes.
        self.assertTrue(baseline["evaluable"],baseline["errors"])
        self.assertEqual(baseline["blockEvaluation"]["metrics"],current["metrics"])
        self.assertNotEqual(baseline["blockRecord"]["sourceReferences"][0]["sha256"],
                            current["sourceBindings"]["clientLedgerSha256"])

    def test_cap_minimum_and_strict_semantic_cutoff_violations_stay_synthetic(self):
        self.client[2]["sendtoReturnMonoNs"]=str(int(self.client[2]["sendtoReturnMonoNs"])+1)
        self.client[2]["eventMonoNs"]=self.client[2]["sendtoReturnMonoNs"]
        for row in self.client[3:]:
            for field in ("eventMonoNs","recvfromReturnMonoNs","semanticDecisionMonoNs"):
                if row[field] is not None:row[field]=str(int(row[field])+1)
        block=self.build()["block"]
        self.assertEqual(["D_CAP"],block["violations"]);self.assertEqual("SYNTHETIC_FAIL",block["result"])
        registry=json.loads(self.ctx.registry);registry["claims"][0]["minimumRetryTransitions"]=2
        self.ctx.registry=gate.chain.encode(registry);self.rebind()
        self.assertIn("MIN_RETRY_TRANSITIONS",self.build()["block"]["violations"])
        decision=int(self.client[2]["sendtoReturnMonoNs"])+80000000
        self.client[3].update(semanticDecisionMonoNs=str(decision),recvfromReturnMonoNs=str(decision-1),
                              eventMonoNs=str(decision))
        self.client[4]["eventMonoNs"]=str(decision+1)
        block=self.build()["block"]
        self.assertIn("RMAX_CAP",block["violations"]);self.assertIn("RESPONSE_SEMANTIC_CUTOFF",block["violations"])

    def test_failed_terminal_is_failure_and_late_terminal_does_not_fake_latch_claim(self):
        self.client[3]["accepted"]=False
        self.client[4].update(terminalState="FAILED",terminalSemantic="SYNTHETIC_FAILED")
        block=self.build()["block"]
        self.assertEqual("SYNTHETIC_FAIL",block["result"]);self.assertIn("TERMINAL_FAILED",block["violations"])
        self.assertIsNone(block["metrics"]["observedSuccessfulResponseLatencyNs"])
        self.client[3]["accepted"]=True
        self.client[4].update(terminalState="COMPLETED",terminalSemantic="RESPONSE_ACCEPTED",
                              eventMonoNs="1000000000")
        result=self.build()
        self.assertEqual("SYNTHETIC_PASS",result["block"]["result"]) # Old semantic endpoint, NOT L2.
        self.assertFalse(result["d11LatchPolicyQualified"])

    def test_missing_counterpart_and_ambiguous_records_publish_no_block(self):
        removed=self.server.pop(0)
        result=self.build(False);self.assertTrue(result["missingEvidence"])
        self.server.insert(0,removed)
        self.client.insert(1,copy.deepcopy(self.client[0]))
        result=self.build(False);self.assertFalse(result["missingEvidence"])
        self.client.pop(1)
        self.client[0]["schemaVersion"]="UNMATCHED_RECORDS_CAUSE_UNKNOWN"
        result=self.build(False);self.assertFalse(result["missingEvidence"])

    def test_payload_size_reference_family_and_peer_causality_conflicts_rejected(self):
        baseline=copy.deepcopy(self.server)
        self.server[2]["payloadBytes"]+=1;self.build(False);self.server=copy.deepcopy(baseline)
        self.server[2]["responseToAttempt"]=9;self.build(False);self.server=copy.deepcopy(baseline)
        self.server[2]["messageType"]="UNKNOWN_FAMILY";self.build(False);self.server=copy.deepcopy(baseline)
        response=self.server.pop(2)
        response.update(eventMonoNs="1",sendtoCallStartMonoNs="0",sendtoReturnMonoNs="1")
        self.server.insert(0,response)
        self.build(False)

    def test_retry_rto_and_terminal_reduction_errors_fail_closed(self):
        baseline=copy.deepcopy(self.client)
        self.client.pop(1);self.build(False);self.client=copy.deepcopy(baseline)
        self.client[1]["timeoutDeadlineMonoNs"]="80001001";self.build(False);self.client=copy.deepcopy(baseline)
        self.client[-1]["eventType"]="RTO_EXPIRED";self.build(False);self.client=copy.deepcopy(baseline)
        self.client[3]["accepted"]=False;self.build(False);self.client=copy.deepcopy(baseline)
        self.build(False,operation="OTHER_OPERATION")

    def test_registered_profile_cap_or_margin_drift_rejected(self):
        original=self.ctx.registry
        for field in ("rtoNs","maxRetryDispatchLagNs","maxSuccessfulResponseLatencyNs","strictA9MarginNs"):
            registry=json.loads(original);registry["claims"][0][field]=str(int(registry["claims"][0][field])+1)
            self.ctx.registry=gate.chain.encode(registry);self.rebind();self.build(False)

    def test_raw_identity_drift_and_source_mutation_require_private_snapshot(self):
        self.client[0]["faultStratumId"]="UNREGISTERED";self.build(False)
        self.client[0]["faultStratumId"]=self.key["faultStratumId"]
        path=next(iter(self.ctx.sources));original=self.ctx.sources[path]
        original_audit=block_gate.raw_gate.audit_identity_endpoint_ledgers_bytes
        def mutate(*args):
            self.ctx.sources[path]=original+b" external mutation after private capture"
            return original_audit(*args)
        with patch.object(block_gate.raw_gate,"audit_identity_endpoint_ledgers_bytes",side_effect=mutate):
            self.build()
        self.build(False)

    def test_raised_missing_or_wrong_child_contract_rejected(self):
        call=block_gate.raw_gate.audit_identity_endpoint_ledgers_bytes
        def corrupt(mode):
            def wrapped(*args):
                result=call(*args)
                if mode=="missing":del result["hostEvidenceQualified"]
                elif mode=="raised":result["hostEvidenceQualified"]=True
                elif mode=="key":result["plannedKey"]["faultStratumId"]="OTHER"
                elif mode=="scope":result["legacyProjectionUsed"]=True
                return result
            return wrapped
        for mode in ("missing","raised","key","scope"):
            with patch.object(block_gate.raw_gate,"audit_identity_endpoint_ledgers_bytes",side_effect=corrupt(mode)):
                self.build(False)

    def test_each_direct_pin_drift_rejected_before_raw_context(self):
        original=Path.read_bytes
        for relative in block_gate.PINS:
            target=(block_gate.ROOT/relative).resolve()
            def changed(path,target=target):
                raw=original(path)
                return raw+b" " if path.resolve()==target else raw
            with patch.object(Path,"read_bytes",changed),patch.object(gate,"_context") as child:
                self.build(False);child.assert_not_called()

    def test_old_profile_schema_conflict_and_isolated_verdict_shape_are_explicit(self):
        profile=json.loads(gate.legacy.PROFILE_PATH.read_bytes())
        old_schema=json.loads(gate.legacy.PROFILE_SCHEMA_PATH.read_bytes())
        errors=list(Draft202012Validator(old_schema).iter_errors(profile))
        self.assertEqual(1,len(errors))
        self.assertEqual(["responseAcceptanceRule"],list(errors[0].path))
        new_schema=json.loads((block_gate.ROOT/"semantic-profile-consumption-v1-candidate.schema.json").read_bytes())
        Draft202012Validator(new_schema).validate(profile)
        promoted=copy.deepcopy(profile);promoted["profileClass"]="OBSERVED_HOST_PROFILE"
        self.assertTrue(list(Draft202012Validator(new_schema).iter_errors(promoted)))
        block=self.build()["block"]
        schema=json.loads((block_gate.ROOT/"d7-identity-block-v1-candidate.schema.json").read_bytes())
        changed=copy.deepcopy(block);changed["result"]="SYNTHETIC_FAIL"
        self.assertTrue(list(Draft202012Validator(schema).iter_errors(changed)))
        changed=copy.deepcopy(block);changed["violations"]=["D_CAP"]
        self.assertTrue(list(Draft202012Validator(schema).iter_errors(changed)))
        changed["result"]="SYNTHETIC_FAIL";Draft202012Validator(schema).validate(changed)

    def test_inventory_server_initiated_operation_without_implicit_mapping(self):
        schedule=json.loads(self.ctx.schedule)
        for claim in schedule["claims"]:claim["operationClassId"]="transfer_chunk"
        self.ctx.schedule=gate.chain.encode(schedule)
        registry=json.loads(self.ctx.registry)
        registry["sourceD7ScheduleSha256"]=gate.sha(self.ctx.schedule)
        for claim in registry["claims"]:
            claim["operationClassId"]="transfer_chunk";claim["initiator"]="SERVER"
        self.ctx.registry=gate.chain.encode(registry)
        self.client,self.server=self.server,self.client
        for role,rows in (("CLIENT",self.client),("SERVER",self.server)):
            for row in rows:
                row["endpointRole"]=role;row["initiator"]="SERVER"
                row["localClockDomainId"]=role+"-MONOTONIC"
                if row["messageType"]=="B0_PROBE_REQUEST":row["messageType"]="B0_TRANSFER_CHUNK"
                elif row["messageType"]=="B0_PROBE_RESPONSE":row["messageType"]="B0_TRANSFER_CHUNK_ACK"
        self.rebind()
        block=self.build()["block"]
        self.assertEqual("SERVER",block["operationContext"]["initiator"])
        self.assertEqual("transfer_chunk",block["plannedKey"]["operationClassId"])
        self.assertEqual("70000000",block["metrics"]["observedSuccessfulResponseLatencyNs"])


if __name__=="__main__":
    unittest.main()
