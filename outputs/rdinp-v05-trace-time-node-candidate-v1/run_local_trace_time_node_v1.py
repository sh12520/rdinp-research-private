"""Only new finite Node/Python timeline comparison, complete process byte journals."""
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
from datetime import datetime,timezone
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PY=ROOT/'outputs/rdinp-v05-trace-event-time-candidate-v1'
sys.path.insert(0,str(PY))
import trace_event_time_v1 as reference
import test_trace_event_time_v1 as fixtures
from run_local_trace_event_time_v1 import pins
NODE_LOSS=ROOT/'outputs/rdinp-v05-indexed-loss-node-candidate-v1'
sys.path.insert(0,str(NODE_LOSS))
import run_local_indexed_loss_node_v1 as loss_fixtures
NODE=shutil.which('node')
if NODE is None:raise RuntimeError('Node required; comparison must not be skipped')
SCRIPT=HERE/'trace_time_node_v1.js'
sha,encode,b64=reference.sha,fixtures.encode,fixtures.b64
JOURNAL=[]
COMPARISONS=[]
PRIOR='outputs/rdinp-v05-trace-event-time-candidate-v1/validation-v1-20261008.json'
PRIOR_PIN='604660ef6d6538ce60af0d0d63a06a417f284360db99416f1ed3e0688baf8d46'
CONTROL_PATHS=loss_fixtures.CONTROL_PATHS+[
    'outputs/rdinp-v05-indexed-loss-node-candidate-v1/indexed_loss_node_v1.js',
    'outputs/rdinp-v05-trace-event-time-candidate-v1/trace_event_time_v1.py',
    'outputs/6g-rdinp-v0.5-reliability-candidate/negotiation_semantics_node_v1.js']
assert len(CONTROL_PATHS)==len(set(CONTROL_PATHS))==22


def envelope(inputs):
    byte_keys=('planBase64','flowBase64','lossBase64','traceBase64','timelineBase64')
    sha_keys=('expectedPlanSha256','expectedFlowSha256','expectedLossSha256','expectedTraceSha256','expectedTimelineSha256')
    return dict(zip(byte_keys,[b64(x) for x in inputs[:5]]),**dict(zip(sha_keys,inputs[5:])))
def call(raw,label,inline=None):
    command=[NODE,str(SCRIPT)] if inline is None else [NODE,'-e',inline]
    done=subprocess.run(command,input=raw,capture_output=True,cwd=HERE,timeout=30,check=False)
    row=dict(ordinal=len(JOURNAL)+1,label=label,command=command,cwd=str(HERE),exitCode=done.returncode)
    for key,data in (('stdin',raw),('stdout',done.stdout),('stderr',done.stderr)):
        row[key+'Base64']=b64(data);row[key+'Sha256']=sha(data)
    JOURNAL.append(row);return done
def compare(inputs,label,accepted,expected=None):
    py=reference.audit_trace_event_time_bytes(*inputs)
    assert py['traceEventTimeAuditValid'] is accepted,(label,py['errors'])
    if expected is not None:assert encode(py)==encode(expected),label
    done=call(encode(envelope(inputs)),label)
    assert done.returncode==0 and done.stderr==b'',(label,done.returncode,done.stderr)
    node=json.loads(done.stdout)
    for key in ('recordVersion','qualificationStatus','traceEventTimeAuditValid','selectedEventTimeJoined'):
        assert node[key]==py[key],(label,key,node,py)
    assert all(node[key] is False for key in reference.FALSE)
    if accepted:assert encode(node)==encode(py),(label,node,py)
    else:assert node['errors'] and type(node['errors']) is list
    COMPARISONS.append(dict(label=label,processOrdinal=len(JOURNAL),pythonResult=py,nodeResult=node,
        completeCanonicalSuccessfulOutputCompared=accepted,diagnosticWordingCompared=False))
    return py


def second_attempt(reject=False):
    flow,loss=loss_fixtures.distinct_reordered(reject)
    _,_,trace,timeline=fixtures.sample(reject,copies=2,reordered=True)
    for row,times in zip(trace['phases'],timeline['phases']):
        row['responseToAttempt']=2;times['responseReceiveAtMs'][1]=None
    return flow,loss,trace,timeline


class TraceTimeNodeTests(unittest.TestCase):
    def test_saved_48_ordinary_full_byte_records(self):
        raw=(PY/'local-run-v1-20261008.json').read_bytes();assert sha(raw)=='c4562fe27f6de1511b2453b7283c23fc5447986954a0f66be5cd211b734c14ab'
        rows=[row for row in json.loads(raw)['suppliedTimelineRecords'] if 'controlledReadPath' not in row['extra']]
        self.assertEqual((48,11),(len(rows),sum(row['result']['traceEventTimeAuditValid'] for row in rows)))
        for row in rows:
            compare([base64.b64decode(x,validate=True) for x in row['supplied']]+row['externalSha256'],
                'preserved-'+row['label'],row['result']['traceEventTimeAuditValid'],row['result'])

    def test_selected_second_attempt_and_all_request_history_global_identity(self):
        for reject in (False,True):
            values=second_attempt(reject);out=compare(fixtures.inputs(values),'second-attempt-reordered-'+str(reject),True)
            self.assertEqual(2,out['originalIndexedFlowLossAudit']['originalPhaseLossAudits'][0]['responseScope']['distinctAttemptCount'])
            self.assertEqual(0,out['phaseEventTimeJoins'][0]['selectedResponseEgressIndex'])
            flow=values[0];first=loss_fixtures.fixtures.fixture.get_flow(flow,0);phase=loss_fixtures.fixtures.fixture.get_flow(flow,1)
            identity=json.loads(base64.b64decode(first['initiatorEgress'][0]))['messageId']
            q=json.loads(base64.b64decode(phase['initiatorEgress'][0]));q['messageId']=identity;qraw=encode(q)
            response=json.loads(base64.b64decode(phase['arrivalResponseMappings'][0]['responseBase64']))
            response['requestPayloadSha256']=sha(reference.loss_api.flow_api.phase_link.message.canonicalize(q));rraw=encode(response)
            phase['initiatorEgress'][0]=b64(qraw);phase['arrivalResponseMappings'][0].update(requestBase64=b64(qraw),responseBase64=b64(rraw))
            phase['responderEgress'][1]['responseBase64']=b64(rraw);loss_fixtures.fixtures.fixture.set_flow(flow,1,phase)
            inputs=fixtures.inputs(values)
            old_loss=reference.loss_api.audit_indexed_flow_loss_bytes(inputs[0],inputs[1],inputs[2],*inputs[5:8])
            self.assertTrue(old_loss['indexedFlowLossAuditValid'])
            compare(inputs,'unselected-request-cross-phase-message-id-'+str(reject),False)

    def test_trace_closed_shapes_types_and_no_self_qualification(self):
        changes=(('root-extra',lambda v:v[2].update(approved=True)),('qualified-host',lambda v:v[2].update(hostEvidenceQualified=True)),
            ('qualified-signature',lambda v:v[2].update(signatureEvidenceValidated=True)),('phase-extra',lambda v:v[2]['phases'][0].update(approved=True)),
            ('attempts-bool',lambda v:v[2]['phases'][0].update(requestAttemptsSent=True)),('trace-source-plan',lambda v:v[2].update(sourcePlanSha256='0'*64)),
            ('clock-origin-type',lambda v:v[3].update(clockOriginId=42)),('clock-origin-too-long',lambda v:v[3].update(clockOriginId='x'*129)))
        for label,change in changes:
            values=fixtures.sample();change(values);compare(fixtures.inputs(values),'additional-negative-'+label,False)

    def test_equivalent_trace_and_timeline_json_wire_layouts(self):
        for reject in (False,True):
            for ordinal,key in ((3,'traceSha256'),(4,None)):
                inputs=fixtures.inputs(fixtures.sample(reject));value=reference.decode(inputs[ordinal]);inputs[ordinal]=json.dumps(value,indent=2).encode()
                inputs[ordinal+5]=sha(inputs[ordinal])
                if key:
                    timeline=reference.decode(inputs[4]);timeline[key]=inputs[ordinal+5];inputs[4]=encode(timeline);inputs[9]=sha(inputs[4])
                compare(inputs,'pretty-wire-'+str(ordinal)+'-'+str(reject),True)

    def test_same_tick_arithmetic_is_not_runtime_order_attestation(self):
        for reject in (False,True):
            values=fixtures.sample(reject);phase=values[2]['phases'][-1];row=values[3]['phases'][-1];at=phase['startMs']
            row.update(arrivalAtMs=[at],responseSendAtMs=[at],responseReceiveAtMs=[at]);phase['completedAtMs']=at;values[2]['terminalAtMs']=at+1
            out=compare(fixtures.inputs(values),'same-tick-causality-'+str(reject),True)
            self.assertEqual(0,out['phaseEventTimeJoins'][-1]['responseEventTimeRows'][0]['deliveredExchangeElapsedMs'])
            self.assertFalse(out['sharedClockProvenanceVerified'])

    def test_cli_and_ten_mandatory_direct_api_arguments(self):
        good=envelope(fixtures.inputs(fixtures.sample()))
        negatives=(('empty',b''),('duplicate',b'{"timelineBase64":"A","timelineBase64":"B"}'),('invalid-utf8',b'\xff'),
            ('nonfinite',b'{"x":NaN}'),('root-array',b'[]'),('extra',encode(dict(good,approved=True))),
            ('missing',encode({k:v for k,v in good.items() if k!='expectedTimelineSha256'})),('bad-base64',encode(dict(good,traceBase64='%%%'))),
            ('base64-type',encode(dict(good,timelineBase64=True))),('noncanonical-base64',encode(dict(good,timelineBase64=good['timelineBase64']+'\n'))))
        for label,raw in negatives:
            done=call(raw,'cli-negative-'+label);self.assertEqual(2,done.returncode);self.assertEqual(b'',done.stdout);self.assertTrue(done.stderr)
        expressions=[('missing','')];base=["Buffer.from('{}')"]*5+["'x'"]*5
        for index in range(5):
            changed=list(base);changed[index]="'not bytes'";expressions.append(('source-not-buffer-'+str(index),','.join(changed)))
        changed=list(base);changed[5]='false';expressions.extend([('digest-types',','.join(changed)),('only-nine',','.join(base[:9]))])
        for label,expression in expressions:
            inline='const api=require('+json.dumps(str(SCRIPT))+');process.stdout.write(JSON.stringify(api.auditTraceEventTimeBytes('+expression+"))+'\\n');"
            done=call(b'','direct-api-negative-'+label,inline);self.assertEqual(0,done.returncode)
            out=json.loads(done.stdout);self.assertFalse(out['traceEventTimeAuditValid']);self.assertTrue(out['errors']);self.assertTrue(all(out[key] is False for key in reference.FALSE))

    def test_22_dependency_read_drifts_without_real_file_edits(self):
        for relative in CONTROL_PATHS:
            inline="const fs=require('node:fs'),path=require('node:path');const api=require("+json.dumps(str(SCRIPT))+");"+\
                "const original=fs.readFileSync;const target=path.resolve("+json.dumps(str(ROOT/relative))+");"+\
                "fs.readFileSync=function(file,...args){const raw=original.call(fs,file,...args);return typeof file==='string'&&path.resolve(file)===target?Buffer.concat([raw,Buffer.from(' ')]):raw;};"+\
                "process.stdout.write(JSON.stringify(api.cliBytes(original(0)))+'\\n');"
            done=call(encode(envelope(fixtures.inputs(fixtures.sample()))),'controlled-read-drift-'+relative,inline)
            self.assertEqual(0,done.returncode);out=json.loads(done.stdout)
            self.assertFalse(out['traceEventTimeAuditValid']);self.assertEqual(['preserved dependency pin drift: '+relative],out['errors'])
            self.assertTrue(all(out[key] is False for key in reference.FALSE))


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--evidence-output',type=Path,required=True)
    args=parser.parse_args()
    if args.evidence_output.exists():raise FileExistsError('preserve evidence: choose new version')
    expected=pins(sha);raw=(ROOT/PRIOR).read_bytes();assert sha(raw)==PRIOR_PIN
    expected.update(json.loads(raw)['artifactsAndIndexSha256']);expected[PRIOR]=PRIOR_PIN
    for file in HERE.iterdir():
        if file.suffix in ('.py','.js'):expected[file.relative_to(ROOT).as_posix()]=sha(file.read_bytes())
    def snapshot():
        actual={name:sha((ROOT/name).read_bytes()) for name in expected};assert actual==expected;return actual
    before=snapshot();start=time.monotonic();stream=io.StringIO()
    result=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(TraceTimeNodeTests))
    after=snapshot();owner=json.loads((ROOT/'outputs/rdinp-v3b0-owner-decision-intake-v2-20260924.json').read_bytes())
    flags={key:owner[key] for key in ('approved','protocolDecisionFrozen','formalHostRunAllowed')};assert all(value is False for value in flags.values())
    record=dict(recordVersion='RDINP-V05-TRACE-TIME-NODE-LOCAL-RUN-V1-CANDIDATE',qualificationStatus=reference.Q,
        recordedAtUtc=datetime.now(timezone.utc).isoformat(),pythonVersion=platform.python_version(),command=sys.argv,
        testsRun=result.testsRun,failures=len(result.failures),errors=len(result.errors),skipped=len(result.skipped),
        exitCode=0 if result.wasSuccessful() else 1,durationSeconds=round(time.monotonic()-start,6),terminalText=stream.getvalue(),
        sourceSha256Before=before,sourceSha256After=after,sourceHashesUnchanged=before==after,
        actualNodeProcessCalls=JOURNAL,runtimeComparisons=COMPARISONS,privateReadDriftPaths=CONTROL_PATHS,
        NodeSourcesExecutedPython=False,originalTraceHistoryAuditGeneratedIndependentlyByNode=True,sharedPythonOutputFieldsAreContractReferences=True,
        originalUnitSuitesRun=0,ownerFlags=flags,productionSchemaOrEnumModified=False,actualNetworkOrEndpointObserved=False,fullProtocolQualified=False)
    raw=encode(record)+b'\n'
    with args.evidence_output.open('xb') as output:output.write(raw)
    print(json.dumps(dict(path=str(args.evidence_output.resolve()),sha256=sha(raw),testsRun=result.testsRun,failures=len(result.failures),
        errors=len(result.errors),skipped=len(result.skipped),exitCode=record['exitCode'],durationSeconds=record['durationSeconds'],
        sourcePins=len(before),actualNodeCalls=len(JOURNAL),comparisons=len(COMPARISONS),
        successfulOutputComparisons=sum(row['completeCanonicalSuccessfulOutputCompared'] for row in COMPARISONS),terminalText=stream.getvalue()),sort_keys=True))
    return record['exitCode']


if __name__=='__main__':raise SystemExit(main())
