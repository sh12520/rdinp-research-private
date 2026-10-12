"""Recompute preserved candidate byte joins and helper outputs; no processes or old suites."""
import argparse
import base64
import json
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
import trace_event_time_v1 as api
from run_local_trace_event_time_v1 import HERE,ROOT,pins,PRIOR
from run_local_indexed_loss_v1 import MANIFEST


def encode(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()
def b64bytes(value):
    raw=base64.b64decode(value,validate=True);assert base64.b64encode(raw).decode()==value
    return raw
def unpack(value):
    if type(value) is dict:
        assert set(value)=={'bytesBase64'};return b64bytes(value['bytesBase64'])
    if type(value) is list:return [unpack(x) for x in value]
    return value
def check(source,base=ROOT):
    for name,pin in source.items():
        path=ROOT/name if name.startswith('outputs/') else base/name
        assert api.sha(path.read_bytes())==pin,name
    return len(source)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--validation-output',type=Path,required=True)
    args=parser.parse_args()
    if args.validation_output.exists():raise FileExistsError('preserve evidence: choose new version')
    report=json.loads((HERE/'test-report-v1-20261008.json').read_bytes());check(report['sha256'])
    raw=(ROOT/report['actualRun']['path']).read_bytes();assert api.sha(raw)==report['actualRun']['sha256']
    run=json.loads(raw)
    for key in ('testsRun','failures','errors','skipped','exitCode','durationSeconds'):assert run[key]==report['actualRun'][key]
    assert run['sourceSha256Before']==run['sourceSha256After'] and run['sourceHashesUnchanged'] is True
    assert check(run['sourceSha256Before'])==275;check(pins(api.sha))
    assert run['originalFunctionsActuallyDelegated'] is True and run['originalUnitSuitesRun']==0
    assert run['independentNodeTimelineComparison'] is False and run['actualNetworkOrEndpointObserved'] is False
    assert set(report['qualification'])==set(api.FALSE) and all(x is False for x in report['qualification'].values())
    allowed={api.LOSS_SOURCE,api.TRACE_SOURCE,api.loss_api.V05/'negotiation_terminal_trace.py'}
    rows=run['suppliedTimelineRecords'];assert len(rows)==51
    original=Path.read_bytes;controls=set();seen=set();accepted=0
    for row in rows:
        assert row['label'] not in seen;seen.add(row['label'])
        inputs=[b64bytes(x) for x in row['supplied']]+row['externalSha256']
        controlled=row['extra'].get('controlledReadPath')
        if controlled:
            target=ROOT/controlled;assert target in allowed and target not in controls;controls.add(target)
            def read(path):
                data=original(path);return data+b' ' if path.resolve()==target.resolve() else data
            with patch.object(Path,'read_bytes',read):actual=api.audit_trace_event_time_bytes(*inputs)
            assert actual['traceEventTimeAuditValid'] is False
        else:actual=api.audit_trace_event_time_bytes(*inputs)
        assert encode(actual)==encode(row['result']),row['label']
        assert all(actual[field] is False for field in api.FALSE)
        accepted+=actual['traceEventTimeAuditValid']
    assert accepted==11 and controls==allowed
    functions={'audit_indexed_flow_loss_bytes':api.loss_api.audit_indexed_flow_loss_bytes,
        'audit_trace_transcript_attempt_histories_bytes':api.trace_api.audit_trace_transcript_attempt_histories_bytes}
    calls=run['actualHelperCalls'];assert len(calls)==71
    for ordinal,row in enumerate(calls,1):
        assert row['ordinal']==ordinal
        try:actual=functions[row['function']](*unpack(row['suppliedArguments']))
        except ValueError as exc:assert str(exc)==row['raisedValueError']
        else:assert encode(actual)==encode(row['result'])
    assert run['helperCallCounts']==report['actualRun']['actualHelperCalls']=={
        name:sum(row['function']==name for row in calls) for name in functions}
    by_label={row['label']:row for row in rows}
    counter=by_label['selected-receive-detached-from-completion'];sources=[b64bytes(x) for x in counter['supplied']]
    flow=api.decode(sources[1]);trace=api.decode(sources[3]);timeline=api.decode(sources[4]);pairs=[];histories=[]
    for row in flow['phases']:
        phase=api.decode(api.loss_api.flow_api.flow_bytes(row['flowBase64']));mapping=phase['arrivalResponseMappings'][row['selectedArrivalIndex']]
        pairs.append((b64bytes(mapping['requestBase64']),b64bytes(mapping['responseBase64'])))
        histories.append([b64bytes(x) for x in phase['initiatorEgress']])
    old=functions['audit_trace_transcript_attempt_histories_bytes'](sources[0],sources[3],pairs,histories)
    assert old['valid'] is True and encode(old)==encode(counter['extra']['originalTraceHistoryAudit'])
    assert timeline['phases'][0]['responseReceiveAtMs'][0]==trace['phases'][0]['completedAtMs']+1
    assert counter['result']['traceEventTimeAuditValid'] is False
    exceeded=by_label['delivered-exchange-C-exceeded']['result'];assert exceeded['traceEventTimeAuditValid'] is True
    assert exceeded['candidateCleanExchangeBoundsHeldForDeliveredResponsesInGivenTimeline'] is False
    assert exceeded['phaseEventTimeJoins'][-1]['responseEventTimeRows'][0]['deliveredExchangeElapsedMs']==71
    cadence=by_label['request-retry-cadence-differs']['result'];assert cadence['traceEventTimeAuditValid'] is True
    assert cadence['candidateRequestRetryCadenceHeldInGivenTimeline'] is False
    late=by_label['late-unselected-delivered-response']['result'];assert late['traceEventTimeAuditValid'] is True
    assert late['phaseEventTimeJoins'][0]['responseEventTimeRows'][0]['receiveAtMs']==500
    assert late['candidateCleanExchangeBoundsHeldForDeliveredResponsesInGivenTimeline'] is False
    earlier=by_label['earlier-delivered-response-no-latch-proof']['result']
    assert earlier['traceEventTimeAuditValid'] is True and earlier['phaseEventTimeJoins'][0]['earlierDeliveredResponseEgressIndices']==[0]
    assert earlier['firstEligibleResponseSelectedVerified'] is False
    history=[];manifest=json.loads((ROOT/MANIFEST).read_bytes())
    for row in manifest['historyReports']:
        path=ROOT/row['path'];raw=path.read_bytes();assert api.sha(raw)==row['sha256']
        old=json.loads(raw);count=check(old.get('sha256',old.get('artifactsSha256')),path.parent);assert count==row['sourcePinCount']
        history.append(dict(path=row['path'],pins=count,unchanged=True))
    prior=[]
    for directory,pin in PRIOR.items():
        name='outputs/'+directory+'/validation-v1-20261008.json';raw=(ROOT/name).read_bytes();assert api.sha(raw)==pin
        count=check(json.loads(raw)['artifactsAndIndexSha256']);prior.append(dict(path=name,pins=count,unchanged=True))
    owner=json.loads((ROOT/'outputs/rdinp-v3b0-owner-decision-intake-v2-20260924.json').read_bytes())
    flags={key:owner[key] for key in ('approved','protocolDecisionFrozen','formalHostRunAllowed')}
    assert run['ownerFlags']==flags and all(value is False for value in flags.values())
    artifact_pins={file.relative_to(ROOT).as_posix():api.sha(file.read_bytes()) for file in HERE.iterdir() if file.is_file()}
    index=ROOT/'outputs/6g-rdinp-v0.5-reliability-candidate/PROTOCOL-CONFORMANCE-INDEX-v30-20261008.md'
    artifact_pins[index.relative_to(ROOT).as_posix()]=api.sha(index.read_bytes())
    validation=dict(recordVersion='RDINP-V05-TRACE-EVENT-TIME-SAVED-VALIDATION-V1-CANDIDATE',qualificationStatus=api.Q,
        recordedAtUtc=datetime.now(timezone.utc).isoformat(),valid=True,verifiedSavedRecords=51,acceptedRecords=11,rejectedRecords=40,
        controlledReadDriftCount=3,verifiedActualHelperCalls=71,checkedSourcePins=275,priorArtifactsUnchanged=prior,
        historicalReportsUnchanged=history,artifactsAndIndexSha256=artifact_pins,ownerFlags=flags,qualification=report['qualification'],
        processesStartedByThisValidator=0,originalUnitSuitesRunByThisValidator=0,remoteOrEndpointObserved=False,completeGoalAchieved=False)
    data=encode(validation)+b'\n'
    with args.validation_output.open('xb') as output:output.write(data)
    print(json.dumps(dict(path=str(args.validation_output.resolve()),sha256=api.sha(data),**validation),sort_keys=True))


if __name__=='__main__':main()
