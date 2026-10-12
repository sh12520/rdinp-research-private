"""Finite local compatibility/semantic rejection vectors, never a domain migration."""
import base64
import copy
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from jsonschema import Draft202012Validator
import domain_compatibility_v1 as domain

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'rdinp-v3b0-d7-identity-node-candidate-v1'))
import test_identity_block_node_v1 as old_fixture
for module,path in ((domain,HERE/'domain_compatibility_v1.py'),
        (old_fixture,HERE.parent/'rdinp-v3b0-d7-identity-node-candidate-v1/test_identity_block_node_v1.py')):
    if Path(module.__file__).resolve()!=path.resolve():raise ValueError('unexpected fixture/auditor module origin')
NODE=shutil.which('node')


class DomainCompatibilityV1Tests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(NODE,'actual independent Node required, no skip or fallback')
        self.sources=[(domain.ROOT/path).read_bytes() for _,path,_ in domain.INPUTS]
        self.digests=[pin for _,_,pin in domain.INPUTS]

    def payload(self):
        out={}
        for (name,_,_),raw,digest in zip(domain.INPUTS,self.sources,self.digests):
            out[name+'Base64']=base64.b64encode(raw).decode('ascii')
            out[name+'Sha256']=digest
        return out

    def node(self,payload,want=True,raw=None):
        process=subprocess.run([NODE,str(HERE/'domain_compatibility_node_v1.js')],
            input=json.dumps(payload,separators=(',',':')).encode() if raw is None else raw,
            capture_output=True,timeout=30)
        self.assertEqual(0 if want else 1,process.returncode,process.stderr.decode('utf-8','replace'))
        result=json.loads(process.stdout)
        self.assertIs(result['sourceAuditValid'],want,result['errors'])
        for field in domain.FALSE:self.assertIs(result[field],False)
        return result,process.stdout

    def fixture(self):
        item=old_fixture.IndependentNodeBlockV1Tests(methodName='runTest')
        item.setUp();self.addCleanup(item.doCleanups)
        return item

    def test_independent_audit_full_bytes_equal_and_no_direct_match(self):
        py=domain.audit_domain_inputs_bytes(*self.sources,*self.digests)
        node,raw=self.node(self.payload())
        self.assertEqual(py,node)
        self.assertEqual(json.dumps(py,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode(),raw)
        self.assertTrue(py['sourceAuditValid'])
        self.assertEqual([],py['commonWireMessageTypes'])
        self.assertEqual([False]*4,[p['hasDirectFamilyMatch'] for p in py['phaseFamilyRows']])
        self.assertEqual(12,py['registeredOperationFamilyCount'])
        self.assertEqual(24,py['registeredWireMessageTypeCount'])
        self.assertTrue(py['messageTypePropertyAllowsTargetNames'])
        self.assertFalse(py['directJoinSupported'])

    def test_unchanged_b0_baseline_still_has_independent_full_block_comparison(self):
        item=self.fixture();node=item.node(item.payload())
        self.assertEqual('SYNTHETIC_PASS',node['block']['result'])
        self.assertTrue(node['independentBlockBytesCompared'])

    def test_schema_valid_v05_names_do_not_admit_into_pinned_b0_semantic_family(self):
        item=self.fixture();f=item.f
        baseline_client,baseline_server=copy.deepcopy(f.client),copy.deepcopy(f.server)
        phases=json.loads(self.sources[1])['phases']
        for phase in phases:
            with self.subTest(phase=phase['phaseId']):
                f.client,f.server=copy.deepcopy(baseline_client),copy.deepcopy(baseline_server)
                for row in f.client+f.server:
                    if row['messageType']=='B0_PROBE_REQUEST':row['messageType']=phase['requestType']
                    elif row['messageType']=='B0_PROBE_RESPONSE':row['messageType']=phase['responseType']
                # The unchanged raw validator is structural and identity-only, not a family admission gate.
                raw=old_fixture.raw_fixture.encode_rows(f.client)
                other=old_fixture.raw_fixture.encode_rows(f.server)
                raw_audit=f.raw.check(client=raw,server=other)
                self.assertTrue(raw_audit['valid'])
                py=f.build(False)
                self.assertFalse(py['missingEvidence'])
                self.assertTrue(any('family' in error for error in py['errors']))
                node=item.node(item.payload(False),False)
                self.assertTrue(any('family' in error for error in node['errors']))

    def test_new_phase_operation_classes_fail_current_raw_schema(self):
        item=self.fixture();schema=json.loads(self.sources[2])
        for operation in ('v05_intent_initial','v05_intent_replay','v05_commit_initial','v05_commit_replay'):
            row=copy.deepcopy(item.f.client[0]);row['operationClassId']=operation
            self.assertTrue(list(Draft202012Validator(schema).iter_errors(row)))

    def test_append_phase_and_negotiation_labels_is_not_a_lossless_current_raw_join(self):
        item=self.fixture();schema=json.loads(self.sources[2])
        for field,value in (('phaseId','INTENT_INITIAL'),('negotiationId','synthetic'),('phasePlanSha256',self.digests[1]),
                            ('requestWireSha256','a'*64),('requestJcsSha256','a'*64)):
            row=copy.deepcopy(item.f.client[0]);row[field]=value
            self.assertTrue(list(Draft202012Validator(schema).iter_errors(row)))

    def test_external_digest_missing_bool_wrong_or_nonbytes_rejected_by_python(self):
        for index in range(3):
            for value in (None,False,'0'*64):
                args=self.sources+list(self.digests);args[3+index]=value
                self.assertFalse(domain.audit_domain_inputs_bytes(*args)['sourceAuditValid'])
            for value in (None,bytearray(self.sources[index]),self.sources[index].decode(),b''):
                args=self.sources+list(self.digests);args[index]=value
                self.assertFalse(domain.audit_domain_inputs_bytes(*args)['sourceAuditValid'])

    def test_self_rehashed_inventory_alias_or_schema_additions_need_reviewed_generation(self):
        for index in range(3):
            sources=list(self.sources);changed=json.loads(sources[index])
            if index==0:
                family=next(f for f in changed['operationFamilies'] if f['operationClassId']=='probe')
                family.update(requestType='INTENT_REQUEST',responseType='INTENT_DECISION')
            elif index==1:changed['phases'][0]['requestType']='B0_PROBE_REQUEST'
            else:changed['properties']['operationClassId']['enum'].append('v05_intent_initial')
            sources[index]=json.dumps(changed,separators=(',',':')).encode()
            expected=list(self.digests);expected[index]=domain.sha(sources[index])
            out=domain.audit_domain_inputs_bytes(*sources,*expected)
            self.assertFalse(out['sourceAuditValid'])
            self.assertIn('unreviewed source generation',out['errors'][0])
            payload=self.payload();name=domain.INPUTS[index][0]
            payload[name+'Base64']=base64.b64encode(sources[index]).decode()
            payload[name+'Sha256']=expected[index]
            self.node(payload,False)

    def test_source_layout_change_cannot_rewrite_original_inventory_digest(self):
        payload=self.payload();raw=self.sources[0]+b' '
        payload['inventoryBase64']=base64.b64encode(raw).decode()
        self.node(payload,False)
        payload['inventorySha256']=domain.sha(raw)
        self.node(payload,False)

    def test_node_closed_transport_canonical_base64_and_bad_digests_fail(self):
        baseline=self.payload()
        for field,value in (('approved',True),('inventorySha256',None),('phasePlanSha256',True),
                            ('eventSchemaBase64','%%%'),('eventSchemaBase64',''),('inventoryBase64',None)):
            payload=copy.deepcopy(baseline);payload[field]=value;self.node(payload,False)
        for raw in (b'{}',b'[]',b'\xff',b'{"a":1,"a":2}',b'{"x":1e0}'):
            self.node(None,False,raw)

    def test_actual_node_parser_pin_drift_rejected_no_child_python(self):
        helper=HERE.parent/'rdinp-v3b0-d7-identity-node-candidate-v1/strict_json_schema_v1.js'
        code="const fs=require('node:fs'),orig=fs.readFileSync,target=%s;fs.readFileSync=function(p,...a){const r=orig(p,...a);return require('node:path').resolve(p)===target?Buffer.concat([r,Buffer.from(' ')]):r;};try{require(%s);process.stdout.write('UNEXPECTED');process.exitCode=2;}catch(e){process.stdout.write(e.message);}" % (json.dumps(str(helper.resolve())),json.dumps(str((HERE/'domain_compatibility_node_v1.js').resolve())))
        process=subprocess.run([NODE,'-e',code],input=b'',capture_output=True,timeout=30)
        self.assertEqual(0,process.returncode)
        self.assertEqual(b'strict parser byte pin drift',process.stdout)


if __name__=='__main__':unittest.main()
