"""Offline process-byte and full-output replay; zero Node processes or old suites."""
import argparse
import ast
import base64
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PY=ROOT/'outputs/rdinp-v05-indexed-flow-loss-candidate-v1'
sys.path.insert(0,str(PY))
import indexed_flow_loss_v1 as reference
from run_local_indexed_loss_v1 import MANIFEST, preserved_pins


def encode(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()
def b64bytes(value):
    raw=base64.b64decode(value,validate=True);assert base64.b64encode(raw).decode()==value
    return raw
def check(pins,base=ROOT):
    for name,pin in pins.items():
        path=ROOT/name if name.startswith('outputs/') else base/name
        assert reference.sha(path.read_bytes())==pin,name
    return len(pins)
def args_from_envelope(raw):
    obj=reference.decode(raw)
    assert set(obj)=={'planBase64','flowBase64','lossBase64','expectedPlanSha256','expectedFlowSha256','expectedLossSha256'}
    return [b64bytes(obj[key]) for key in ('planBase64','flowBase64','lossBase64')]+[obj[key] for key in ('expectedPlanSha256','expectedFlowSha256','expectedLossSha256')]


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--validation-output',type=Path,required=True)
    args=parser.parse_args()
    if args.validation_output.exists():raise FileExistsError('preserve evidence: choose new version')
    sha=reference.sha;report=json.loads((HERE/'test-report-v1-20261008.json').read_bytes());check(report['sha256'])
    raw=(ROOT/report['actualRun']['path']).read_bytes();assert sha(raw)==report['actualRun']['sha256']
    run=json.loads(raw)
    for key in ('testsRun','failures','errors','skipped','exitCode','durationSeconds'):assert run[key]==report['actualRun'][key]
    assert run['sourceSha256Before']==run['sourceSha256After'] and run['sourceHashesUnchanged'] is True
    assert check(run['sourceSha256Before'])==266
    check(preserved_pins(sha))
    assert run['NodeSourcesExecutedPython'] is False and run['originalUnitSuitesRun']==0
    assert run['originalLossAuditOutputsGeneratedIndependentlyByNode'] and run['sharedPythonOutputFieldsAreContractReferences']
    assert set(report['qualification'])==set(reference.FALSE) and all(value is False for value in report['qualification'].values())
    source=(HERE/'indexed_loss_node_v1.js').read_text(encoding='utf-8')
    assert 'child_process' not in source and 'spawn(' not in source and 'exec(' not in source
    assert 'checkPins(); // Before loading' in source and '    checkPins();' in source
    tree=ast.parse((HERE/'run_local_indexed_loss_node_v1.py').read_text(encoding='utf-8'))
    assert len([node for node in ast.walk(tree) if isinstance(node,ast.FunctionDef) and node.name.startswith('test_')])==7
    allowed={
        'outputs/rdinp-v05-negotiation-flow-node-candidate-v1/negotiation_flow_node_v1.js',
        'outputs/rdinp-v05-indexed-flow-loss-candidate-v1/indexed_flow_loss_v1.py',
        reference.FLOW_SOURCE.relative_to(ROOT).as_posix(),reference.flow_api.SCHEMA_SOURCE.relative_to(ROOT).as_posix(),
        reference.flow_api.PHASE_SOURCE.relative_to(ROOT).as_posix(),
        *((reference.V05/name).relative_to(ROOT).as_posix() for name in reference.flow_api.phase_link.DEPENDENCIES),
        'outputs/rdinp-v05-phase-flow-node-candidate-v1/phase_flow_node_v1.js',
        'outputs/6g-rdinp-v0.5-reliability-candidate/local_evidence_bundle_node_v1.js',
        'outputs/6g-rdinp-v0.5-reliability-candidate/negotiation_message_schema_node_v1.js',
        'outputs/6g-rdinp-v0.5-reliability-candidate/tests/phase_plan_node_audit.js',
        *((reference.V05/name).relative_to(ROOT).as_posix() for name in reference.LOSS_PINS)}
    assert set(run['privateReadDriftPaths'])==allowed and len(allowed)==19
    calls=run['actualNodeProcessCalls'];assert len(calls)==86
    ordinary={};drifts=set();cli=[];direct=[]
    for ordinal,row in enumerate(calls,1):
        assert row['ordinal']==ordinal and Path(row['cwd']).resolve()==HERE
        command=row['command'];assert Path(command[0]).stem.lower()=='node'
        streams={key:b64bytes(row[key+'Base64']) for key in ('stdin','stdout','stderr')}
        assert all(sha(data)==row[key+'Sha256'] for key,data in streams.items())
        if row['exitCode']==2:
            assert row['label'].startswith('cli-negative-') and streams['stdout']==b'' and streams['stderr']
            assert len(command)==2 and Path(command[1]).resolve()==HERE/'indexed_loss_node_v1.js'
            try:args_from_envelope(streams['stdin'])
            except (ValueError,TypeError,KeyError,UnicodeError,AssertionError):pass
            else:raise AssertionError('saved CLI negative is not malformed')
            cli.append(row['label']);continue
        assert row['exitCode']==0 and streams['stderr']==b''
        out=json.loads(streams['stdout']);assert all(out[key] is False for key in reference.FALSE)
        assert out['qualificationStatus']==reference.Q and out['recordVersion']=='RDINP-V05-INDEXED-FLOW-LOSS-AUDIT-V1-CANDIDATE'
        if row['label'].startswith('controlled-read-drift-'):
            relative=row['label'].removeprefix('controlled-read-drift-');assert relative in allowed and relative not in drifts
            assert len(command)==3 and command[1]=='-e' and json.dumps(str(ROOT/relative)) in command[2]
            assert 'fs.readFileSync=function' in command[2] and "Buffer.from(' ')" in command[2]
            assert out['indexedFlowLossAuditValid'] is False and out['errors']==['preserved dependency pin drift: '+relative]
            baseline=reference.audit_indexed_flow_loss_bytes(*args_from_envelope(streams['stdin']))
            assert baseline['indexedFlowLossAuditValid'] is True
            drifts.add(relative)
        elif row['label'].startswith('direct-api-negative-'):
            assert len(command)==3 and command[1]=='-e' and 'api.auditIndexedFlowLossBytes(' in command[2] and streams['stdin']==b''
            assert out['indexedFlowLossAuditValid'] is False and out['errors'];direct.append(row['label'])
        else:
            assert len(command)==2 and Path(command[1]).resolve()==HERE/'indexed_loss_node_v1.js'
            ordinary[ordinal]=(row,out,streams)
    assert (len(ordinary),len(cli),len(direct))==(51,10,6) and drifts==allowed
    prior=(PY/'local-run-v1-20261008.json').read_bytes();assert sha(prior)=='9f7c4d2a04f5cd973e87a7178887993eface0cd1733ee6b43efb478b2901debd'
    saved={row['label']:row for row in json.loads(prior)['suppliedIndexedLossRecords'] if 'controlledReadPath' not in row['extra']}
    assert len(saved)==33
    seen=set();preserved=set();accepted=0;by_label={}
    for row in run['runtimeComparisons']:
        ordinal=row['processOrdinal'];assert ordinal in ordinary and ordinal not in seen;seen.add(ordinal)
        process,out,streams=ordinary[ordinal];assert process['label']==row['label']
        inputs=args_from_envelope(streams['stdin']);actual=reference.audit_indexed_flow_loss_bytes(*inputs)
        assert encode(actual)==encode(row['pythonResult']) and encode(out)==encode(row['nodeResult'])
        assert row['diagnosticWordingCompared'] is False
        for field in ('recordVersion','qualificationStatus','indexedFlowLossAuditValid','selectedEventDeliveryConsistent','suppliedNoDuplicationProfileConsistent'):
            assert out[field]==actual[field]
        valid=actual['indexedFlowLossAuditValid'];assert row['completeCanonicalSuccessfulOutputCompared'] is valid
        if valid:assert encode(out)==encode(actual);accepted+=1
        else:assert out['errors']
        by_label[row['label']]=(inputs,actual)
        if row['label'].startswith('preserved-'):
            label=row['label'].removeprefix('preserved-');old=saved[label]
            assert inputs[:3]==[b64bytes(x) for x in old['supplied']] and inputs[3:]==old['externalSha256']
            assert encode(actual)==encode(old['result']);preserved.add(label)
    assert seen==set(ordinary) and accepted==16 and len(preserved)==33
    for branch in ('False','True'):
        inputs,out=by_label['distinct-response-reordered-delivered-'+branch]
        flow=reference.decode(inputs[1]);loss=reference.decode(inputs[2])
        for index,phase_join in enumerate(out['phaseEventJoins']):
            assert phase_join['selectedArrivalIndex']==1 and phase_join['selectedResponseEgressIndex']==0
            rows=phase_join['responseEventRows'];assert [r['sourceArrivalIndex'] for r in rows]==[1,0] and [r['dropped'] for r in rows]==[False,True]
            assert rows[0]['responseWireSha256']!=rows[1]['responseWireSha256']
            phase=reference.decode(reference.flow_api.flow_bytes(flow['phases'][index]['flowBase64']))
            messages=[reference.decode(b64bytes(r['responseBase64'])) for r in phase['responderEgress']]
            assert [m['responseToAttempt'] for m in messages]==[2,1]
            assert out['originalPhaseLossAudits'][index]['responseScope']['distinctAttemptCount']==2
            assert loss['phases'][index]['responseDropped']==[False,True]
        assert by_label['distinct-response-reordered-selected-lost-'+branch][1]['indexedFlowLossAuditValid'] is False
        _,edge=by_label['nine-egress-loss-run-reset-'+branch]
        assert edge['originalNegotiationFlowAudit']['suppliedEndpointDatagrams']==(36 if branch=='True' else 72)
        for phase in edge['originalPhaseLossAudits']:
            scope=phase['responseScope']
            assert (scope['actualSendCount'],scope['distinctAttemptCount'],scope['additionalSameAttemptSends'],scope['phaseDirectionMaxConsecutiveLoss'],phase['observedLogicalDatagrams'])==(9,1,8,2,18)
    history=[];manifest=json.loads((ROOT/MANIFEST).read_bytes())
    for row in manifest['historyReports']:
        path=ROOT/row['path'];data=path.read_bytes();assert sha(data)==row['sha256']
        old=json.loads(data);count=check(old.get('sha256',old.get('artifactsSha256')),path.parent);assert count==row['sourcePinCount']
        history.append(dict(path=row['path'],pins=count,unchanged=True))
    prior_validation=ROOT/'outputs/rdinp-v05-indexed-flow-loss-candidate-v1/validation-v1-20261008.json'
    raw=prior_validation.read_bytes();assert sha(raw)=='edefedd08bf843cf2893c6112a7148b8ebd1cba68cd5e252728c1bb6b9d1a140'
    prior_pins=check(json.loads(raw)['artifactsAndIndexSha256'])
    owner=json.loads((ROOT/'outputs/rdinp-v3b0-owner-decision-intake-v2-20260924.json').read_bytes())
    flags={key:owner[key] for key in ('approved','protocolDecisionFrozen','formalHostRunAllowed')}
    assert flags==run['ownerFlags'] and all(value is False for value in flags.values())
    pins={file.relative_to(ROOT).as_posix():sha(file.read_bytes()) for file in HERE.iterdir() if file.is_file()}
    index=ROOT/'outputs/6g-rdinp-v0.5-reliability-candidate/PROTOCOL-CONFORMANCE-INDEX-v29-20261008.md'
    pins[index.relative_to(ROOT).as_posix()]=sha(index.read_bytes())
    validation=dict(recordVersion='RDINP-V05-INDEXED-LOSS-NODE-SAVED-VALIDATION-V1-CANDIDATE',qualificationStatus=reference.Q,
        recordedAtUtc=datetime.now(timezone.utc).isoformat(),valid=True,verifiedActualProcessByteJournals=86,
        completeSuccessfulOutputsCompared=16,rejectionDecisionsCompared=35,preservedOrdinaryByteRecords=33,
        privateReadDriftCount=19,cliExitTwoCount=10,directApiRejectionCount=6,checkedSourcePins=266,
        priorIndexedLossArtifactsUnchanged=prior_pins,historicalReportsUnchanged=history,artifactsAndIndexSha256=pins,
        ownerFlags=flags,qualification=report['qualification'],NodeProcessesStartedByThisValidator=0,
        originalUnitSuitesRunByThisValidator=0,remoteOrEndpointObserved=False,completeGoalAchieved=False)
    data=encode(validation)+b'\n'
    with args.validation_output.open('xb') as output:output.write(data)
    print(json.dumps(dict(path=str(args.validation_output.resolve()),sha256=sha(data),**validation),sort_keys=True))


if __name__=='__main__':main()
