"""New finite Node/Python loss-join comparison with complete process bytes preserved."""
import argparse
import base64
import copy
import io
import json
import platform
import shutil
import subprocess
import sys
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PY=ROOT/'outputs/rdinp-v05-indexed-flow-loss-candidate-v1'
sys.path.insert(0,str(PY))
import indexed_flow_loss_v1 as reference
import test_indexed_flow_loss_v1 as fixtures
from run_local_indexed_loss_v1 import preserved_pins
NODE=shutil.which('node')
if NODE is None: raise RuntimeError('Node required; comparison cannot be skipped')
SCRIPT=HERE/'indexed_loss_node_v1.js'
sha,encode,b64=reference.sha,fixtures.encode,fixtures.b64
JOURNAL=[]
COMPARISONS=[]
PRIOR='outputs/rdinp-v05-indexed-flow-loss-candidate-v1/validation-v1-20261008.json'
PRIOR_PIN='edefedd08bf843cf2893c6112a7148b8ebd1cba68cd5e252728c1bb6b9d1a140'
CONTROL_PATHS=[
    'outputs/rdinp-v05-negotiation-flow-node-candidate-v1/negotiation_flow_node_v1.js',
    'outputs/rdinp-v05-indexed-flow-loss-candidate-v1/indexed_flow_loss_v1.py',
    reference.FLOW_SOURCE.relative_to(ROOT).as_posix(),
    reference.flow_api.SCHEMA_SOURCE.relative_to(ROOT).as_posix(),
    reference.flow_api.PHASE_SOURCE.relative_to(ROOT).as_posix(),
    *[(reference.V05/name).relative_to(ROOT).as_posix() for name in reference.flow_api.phase_link.DEPENDENCIES],
    'outputs/rdinp-v05-phase-flow-node-candidate-v1/phase_flow_node_v1.js',
    'outputs/6g-rdinp-v0.5-reliability-candidate/local_evidence_bundle_node_v1.js',
    'outputs/6g-rdinp-v0.5-reliability-candidate/negotiation_message_schema_node_v1.js',
    'outputs/6g-rdinp-v0.5-reliability-candidate/tests/phase_plan_node_audit.js',
    *[(reference.V05/name).relative_to(ROOT).as_posix() for name in reference.LOSS_PINS]]
assert len(set(CONTROL_PATHS))==len(CONTROL_PATHS)==19


def envelope(inputs):
    return dict(planBase64=b64(inputs[0]),flowBase64=b64(inputs[1]),lossBase64=b64(inputs[2]),
        expectedPlanSha256=inputs[3],expectedFlowSha256=inputs[4],expectedLossSha256=inputs[5])
def call(raw,label,inline=None):
    command=[NODE,str(SCRIPT)] if inline is None else [NODE,'-e',inline]
    completed=subprocess.run(command,input=raw,capture_output=True,cwd=HERE,timeout=30,check=False)
    row=dict(ordinal=len(JOURNAL)+1,label=label,command=command,cwd=str(HERE),exitCode=completed.returncode)
    for key,data in (('stdin',raw),('stdout',completed.stdout),('stderr',completed.stderr)):
        row[key+'Base64']=b64(data);row[key+'Sha256']=sha(data)
    JOURNAL.append(row)
    return completed
def compare(inputs,label,accepted,expected=None):
    py=reference.audit_indexed_flow_loss_bytes(*inputs)
    assert py['indexedFlowLossAuditValid'] is accepted,(label,py['errors'])
    if expected is not None: assert encode(py)==encode(expected),label
    done=call(encode(envelope(inputs)),label)
    assert done.returncode==0 and done.stderr==b'',(label,done.returncode,done.stderr)
    node=json.loads(done.stdout)
    for key in ('recordVersion','qualificationStatus','indexedFlowLossAuditValid','selectedEventDeliveryConsistent','suppliedNoDuplicationProfileConsistent'):
        assert node[key]==py[key],(label,key,node,py)
    assert all(node[key] is False for key in reference.FALSE),label
    if accepted: assert encode(node)==encode(py),(label,node,py)
    else: assert node['errors'] and type(node['errors']) is list
    COMPARISONS.append(dict(label=label,processOrdinal=len(JOURNAL),pythonResult=py,nodeResult=node,
        completeCanonicalSuccessfulOutputCompared=accepted,diagnosticWordingCompared=False))
    return py
def inputs_for(flow,loss,pretty=None):
    fraw=encode(flow);loss=copy.deepcopy(loss);loss['negotiationFlowSha256']=sha(fraw)
    if pretty=='flow': fraw=json.dumps(flow,indent=2).encode();loss['negotiationFlowSha256']=sha(fraw)
    lraw=json.dumps(loss,indent=2).encode() if pretty=='loss' else encode(loss)
    return [fixtures.PLAN,fraw,lraw,reference.PLAN_PIN,sha(fraw),sha(lraw)]


def distinct_reordered(reject):
    flow,loss=fixtures.sample(reject)
    original=fixtures.fixture.fixture
    first=original.transcript(reject);chosen,histories=original.transcript_with_second_attempt_selected(reject)
    for ordinal,row in enumerate(flow['phases']):
        req1,res1=first[ordinal];req2,res2=chosen[ordinal]
        response=json.loads(res2);response['messageId']='00000000-0000-4000-8000-%012d'%(101+ordinal)
        response['signature']['nonce']='synthetic-response-retry-'+str(ordinal)
        res2=encode(response)
        assert req1==histories[ordinal][0] and req2==histories[ordinal][1] and res1!=res2
        phase=dict(recordVersion='RDINP-V05-PHASE-FLOW-V1-CANDIDATE',qualificationStatus=reference.Q,
            sourcePhasePlanSha256=reference.PLAN_PIN,initiatorEgress=[b64(req1),b64(req2)],
            arrivalResponseMappings=[dict(sourceEgressIndex=i,requestBase64=b64(q),responseBase64=b64(r)) for i,(q,r) in enumerate(((req1,res1),(req2,res2)))],
            responderEgress=[dict(sourceArrivalIndex=1,responseBase64=b64(res2)),dict(sourceArrivalIndex=0,responseBase64=b64(res1))])
        fixtures.fixture.set_flow(flow,ordinal,phase);row['selectedArrivalIndex']=1
        loss['phases'][ordinal].update(requestDropped=[False,False],responseDropped=[False,True])
    loss['negotiationFlowSha256']=sha(encode(flow))
    return flow,loss


class IndexedLossNodeTests(unittest.TestCase):
    def test_saved_33_ordinary_records(self):
        raw=(PY/'local-run-v1-20261008.json').read_bytes()
        assert sha(raw)=='9f7c4d2a04f5cd973e87a7178887993eface0cd1733ee6b43efb478b2901debd'
        rows=[row for row in json.loads(raw)['suppliedIndexedLossRecords'] if 'controlledReadPath' not in row['extra']]
        self.assertEqual((33,8),(len(rows),sum(row['result']['indexedFlowLossAuditValid'] for row in rows)))
        for row in rows:
            supplied=[base64.b64decode(x,validate=True) for x in row['supplied']]+row['externalSha256']
            compare(supplied,'preserved-'+row['label'],row['result']['indexedFlowLossAuditValid'],row['result'])

    def test_distinct_response_bytes_reorder_keeps_indices_and_wire_hashes(self):
        for reject in (False,True):
            flow,loss=distinct_reordered(reject)
            out=compare(inputs_for(flow,loss),'distinct-response-reordered-delivered-'+str(reject),True)
            for phase in out['phaseEventJoins']:
                self.assertEqual([1,0],[r['sourceArrivalIndex'] for r in phase['responseEventRows']])
                self.assertEqual([False,True],[r['dropped'] for r in phase['responseEventRows']])
                self.assertNotEqual(phase['responseEventRows'][0]['responseWireSha256'],phase['responseEventRows'][1]['responseWireSha256'])
                self.assertEqual(0,phase['selectedResponseEgressIndex'])
            for audit in out['originalPhaseLossAudits']:
                self.assertEqual(2,audit['responseScope']['distinctAttemptCount'])
            bad=copy.deepcopy(loss);bad['phases'][0]['responseDropped'].reverse()
            compare(inputs_for(flow,bad),'distinct-response-reordered-selected-lost-'+str(reject),False)

    def test_wire_json_layout_does_not_detach_external_bytes(self):
        for reject in (False,True):
            for which in ('flow','loss'):
                flow,loss=fixtures.sample(reject)
                compare(inputs_for(flow,loss,which),'pretty-'+which+'-'+str(reject),True)

    def test_additional_closed_shape_type_controls(self):
        changes=(('loss-root-array',lambda v:[]),('phases-null',lambda v:v.update(phases=None)),
            ('phase-null',lambda v:v['phases'].__setitem__(0,None)),('phase-missing',lambda v:v['phases'][0].pop('requestDropped')),
            ('request-null',lambda v:v['phases'][0].update(requestDropped=None)),('request-object',lambda v:v['phases'][0].update(requestDropped={})),
            ('response-string',lambda v:v['phases'][0].update(responseDropped='false')),('response-null-bit',lambda v:v['phases'][0].update(responseDropped=[None])))
        for label,change in changes:
            flow,loss=fixtures.sample();change(loss)
            supplied=inputs_for(flow,loss)
            if label=='loss-root-array':supplied[2]=b'[]';supplied[5]=sha(supplied[2])
            compare(supplied,'additional-negative-'+label,False)

    def test_actual_send_scope_counts_loss_run_reset_and_budget_edge(self):
        for reject in (False,True):
            flow,loss=fixtures.sample(reject,copies=9)
            for row in flow['phases']:row['selectedArrivalIndex']=8
            for row in loss['phases']:row['responseDropped']=[True,True,False,True,True,False,True,True,False]
            out=compare(inputs_for(flow,loss),'nine-egress-loss-run-reset-'+str(reject),True)
            for audit in out['originalPhaseLossAudits']:
                self.assertEqual(9,audit['responseScope']['actualSendCount']);self.assertEqual(1,audit['responseScope']['distinctAttemptCount'])
                self.assertEqual(8,audit['responseScope']['additionalSameAttemptSends']);self.assertEqual(2,audit['responseScope']['phaseDirectionMaxConsecutiveLoss'])
                self.assertEqual(18,audit['observedLogicalDatagrams'])
            self.assertEqual(36 if reject else 72,out['originalNegotiationFlowAudit']['suppliedEndpointDatagrams'])

    def test_cli_parser_and_six_mandatory_direct_arguments(self):
        good=envelope(inputs_for(*fixtures.sample()))
        negatives=(('empty',b''),('duplicate',b'{"lossBase64":"A","lossBase64":"B"}'),('invalid-utf8',b'\xff'),
            ('nonfinite',b'{"x":NaN}'),('root-array',b'[]'),('extra',encode(dict(good,approved=True))),
            ('missing',encode({k:v for k,v in good.items() if k!='expectedLossSha256'})),
            ('invalid-base64',encode(dict(good,lossBase64='%%%'))),('base64-type',encode(dict(good,flowBase64=True))),
            ('noncanonical-base64',encode(dict(good,lossBase64=good['lossBase64']+'\n'))))
        for label,raw in negatives:
            done=call(raw,'cli-negative-'+label)
            self.assertEqual(2,done.returncode);self.assertEqual(b'',done.stdout);self.assertTrue(done.stderr)
        for label,expression in (('missing',''),('plan-not-buffer',"'not bytes',Buffer.from('{}'),Buffer.from('{}'),'x','y','z'"),
            ('flow-not-buffer',"Buffer.from('{}'),'not bytes',Buffer.from('{}'),'x','y','z'"),
            ('loss-not-buffer',"Buffer.from('{}'),Buffer.from('{}'),'not bytes','x','y','z'"),
            ('digest-types',"Buffer.from('{}'),Buffer.from('{}'),Buffer.from('{}'),false,[],null"),
            ('only-five',"Buffer.from('{}'),Buffer.from('{}'),Buffer.from('{}'),'x','y'")):
            inline='const api=require('+json.dumps(str(SCRIPT))+');process.stdout.write(JSON.stringify(api.auditIndexedFlowLossBytes('+expression+"))+'\\n');"
            done=call(b'','direct-api-negative-'+label,inline)
            self.assertEqual(0,done.returncode);out=json.loads(done.stdout)
            self.assertFalse(out['indexedFlowLossAuditValid']);self.assertTrue(out['errors']);self.assertTrue(all(out[key] is False for key in reference.FALSE))

    def test_nineteen_private_read_drifts_fail_after_module_load(self):
        for relative in CONTROL_PATHS:
            inline="const fs=require('node:fs'),path=require('node:path');const api=require("+json.dumps(str(SCRIPT))+");"+\
                "const original=fs.readFileSync;const target=path.resolve("+json.dumps(str(ROOT/relative))+");"+\
                "fs.readFileSync=function(file,...args){const raw=original.call(fs,file,...args);return typeof file==='string'&&path.resolve(file)===target?Buffer.concat([raw,Buffer.from(' ')]):raw;};"+\
                "process.stdout.write(JSON.stringify(api.cliBytes(original(0)))+'\\n');"
            done=call(encode(envelope(inputs_for(*fixtures.sample()))),'controlled-read-drift-'+relative,inline)
            self.assertEqual(0,done.returncode);out=json.loads(done.stdout)
            self.assertFalse(out['indexedFlowLossAuditValid']);self.assertEqual(['preserved dependency pin drift: '+relative],out['errors'])
            self.assertTrue(all(out[key] is False for key in reference.FALSE))


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--evidence-output',type=Path,required=True)
    args=parser.parse_args()
    if args.evidence_output.exists():raise FileExistsError('preserve evidence: choose new version')
    expected=preserved_pins(sha);prior=(ROOT/PRIOR).read_bytes();assert sha(prior)==PRIOR_PIN
    expected.update(json.loads(prior)['artifactsAndIndexSha256']);expected[PRIOR]=PRIOR_PIN
    for file in HERE.iterdir():
        if file.suffix in ('.py','.js'):expected[file.relative_to(ROOT).as_posix()]=sha(file.read_bytes())
    def snapshot():
        actual={name:sha((ROOT/name).read_bytes()) for name in expected};assert actual==expected
        return actual
    before=snapshot();start=time.monotonic();stream=io.StringIO()
    result=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(IndexedLossNodeTests))
    after=snapshot();owner=json.loads((ROOT/'outputs/rdinp-v3b0-owner-decision-intake-v2-20260924.json').read_bytes())
    flags={key:owner[key] for key in ('approved','protocolDecisionFrozen','formalHostRunAllowed')};assert all(x is False for x in flags.values())
    record=dict(recordVersion='RDINP-V05-INDEXED-LOSS-NODE-LOCAL-RUN-V1-CANDIDATE',qualificationStatus=reference.Q,
        recordedAtUtc=datetime.now(timezone.utc).isoformat(),pythonVersion=platform.python_version(),command=sys.argv,
        testsRun=result.testsRun,failures=len(result.failures),errors=len(result.errors),skipped=len(result.skipped),
        exitCode=0 if result.wasSuccessful() else 1,durationSeconds=round(time.monotonic()-start,6),terminalText=stream.getvalue(),
        sourceSha256Before=before,sourceSha256After=after,sourceHashesUnchanged=before==after,
        actualNodeProcessCalls=JOURNAL,runtimeComparisons=COMPARISONS,privateReadDriftPaths=CONTROL_PATHS,
        NodeSourcesExecutedPython=False,originalLossAuditOutputsGeneratedIndependentlyByNode=True,
        sharedPythonOutputFieldsAreContractReferences=True,originalUnitSuitesRun=0,ownerFlags=flags,
        productionSchemaOrEnumModified=False,actualNetworkOrEndpointObserved=False,fullProtocolQualified=False)
    raw=encode(record)+b'\n'
    with args.evidence_output.open('xb') as output:output.write(raw)
    print(json.dumps(dict(path=str(args.evidence_output.resolve()),sha256=sha(raw),testsRun=result.testsRun,
        failures=len(result.failures),errors=len(result.errors),skipped=len(result.skipped),exitCode=record['exitCode'],
        durationSeconds=record['durationSeconds'],sourcePins=len(before),actualNodeCalls=len(JOURNAL),comparisons=len(COMPARISONS),
        successfulOutputComparisons=sum(row['completeCanonicalSuccessfulOutputCompared'] for row in COMPARISONS),terminalText=stream.getvalue()),sort_keys=True))
    return record['exitCode']


if __name__=='__main__':raise SystemExit(main())
