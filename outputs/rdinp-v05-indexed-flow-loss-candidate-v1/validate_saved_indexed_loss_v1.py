"""Recompute saved candidate bytes/helper outputs only; no original suites or processes."""
import argparse
import base64
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
import indexed_flow_loss_v1 as api
from run_local_indexed_loss_v1 import HERE, ROOT, MANIFEST, PRIOR_VALIDATIONS, preserved_pins


def encode(value): return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()
def b64bytes(value):
    raw = base64.b64decode(value,validate=True); assert base64.b64encode(raw).decode() == value
    return raw
def unpack(value):
    if type(value) is dict:
        assert set(value) == {'bytesBase64'}; return b64bytes(value['bytesBase64'])
    if type(value) is list: return [unpack(x) for x in value]
    return value
def check(pins, base=ROOT):
    for name, digest in pins.items():
        path = ROOT/name if name.startswith('outputs/') else base/name
        assert api.sha(path.read_bytes()) == digest, name
    return len(pins)


def main():
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('--validation-output',required=True,type=Path)
    args=parser.parse_args()
    if args.validation_output.exists(): raise FileExistsError('preserve evidence: choose new version')
    report=json.loads((HERE/'test-report-v1-20261008.json').read_bytes()); check(report['sha256'])
    raw=(ROOT/report['actualRun']['path']).read_bytes(); assert api.sha(raw)==report['actualRun']['sha256']
    run=json.loads(raw)
    for name in ('testsRun','failures','errors','skipped','exitCode','durationSeconds'): assert run[name]==report['actualRun'][name]
    assert run['sourceSha256Before']==run['sourceSha256After'] and run['sourceHashesUnchanged'] is True
    assert check(run['sourceSha256Before'])==257
    assert run['originalFunctionsActuallyDelegated'] is True and run['originalUnitSuitesRun']==0
    assert run['independentNodeComparison'] is False and run['actualNetworkOrEndpointObserved'] is False
    assert set(report['qualification'])==set(api.FALSE) and all(value is False for value in report['qualification'].values())
    preserved=preserved_pins(api.sha); check(preserved)
    original=Path.read_bytes; accepted=0; controls=set(); seen=set()
    allowed={api.FLOW_SOURCE,api.flow_api.SCHEMA_SOURCE,api.flow_api.PHASE_SOURCE,*[api.V05/name for name in api.LOSS_PINS]}
    records=run['suppliedIndexedLossRecords']; assert len(records)==41
    for row in records:
        assert row['label'] not in seen; seen.add(row['label'])
        sources=[b64bytes(x) for x in row['supplied']]; inputs=sources+row['externalSha256']
        controlled=row['extra'].get('controlledReadPath')
        if controlled:
            target=ROOT/controlled; assert target in allowed and target not in controls; controls.add(target)
            def read(path):
                data=original(path); return data+b' ' if path.resolve()==target.resolve() else data
            with patch.object(Path,'read_bytes',read): actual=api.audit_indexed_flow_loss_bytes(*inputs)
            assert actual['indexedFlowLossAuditValid'] is False
        else: actual=api.audit_indexed_flow_loss_bytes(*inputs)
        assert encode(actual)==encode(row['result']),row['label']
        assert all(actual[field] is False for field in api.FALSE)
        accepted+=actual['indexedFlowLossAuditValid']
        if row['label'].startswith('bound-exceeded-'):
            direction=row['label'].removeprefix('bound-exceeded-')
            assert actual['indexedFlowLossAuditValid'] is True and actual[direction+'LossBoundsHeldInGivenTrace'] is False
            assert actual['originalPhaseLossAudits'][0][direction+'Scope']['phaseDirectionMaxConsecutiveLoss']==3
    assert accepted==8 and controls==allowed and len(controls)==8
    functions={'audit_negotiation_flow_bytes':api.flow_api.audit_negotiation_flow_bytes,
        'audit_bidirectional_exchange_loss_bytes':api.loss_api.audit_bidirectional_exchange_loss_bytes}
    calls=run['actualHelperCalls']; assert len(calls)==55
    for ordinal,row in enumerate(calls,1):
        assert row['ordinal']==ordinal
        inputs=unpack(row['suppliedArguments'])
        try: result=functions[row['function']](*inputs)
        except ValueError as exc: assert str(exc)==row['raisedValueError']
        else: assert encode(result)==encode(row['result'])
    assert run['helperCallCounts']==report['actualRun']['actualHelperCalls']=={
        name:sum(row['function']==name for row in calls) for name in functions}
    by_label={row['label']:row for row in records}
    for label in ('identical-request-dropped-index-alias','identical-selected-response-dropped-index-alias'):
        row=by_label[label]; plan,flow_raw,loss_raw=[b64bytes(x) for x in row['supplied']]
        phase=api.decode(api.flow_api.flow_bytes(api.decode(flow_raw)['phases'][0]['flowBase64']))
        loss=api.decode(loss_raw)['phases'][0]
        requests=[b64bytes(x) for x in phase['initiatorEgress']]
        pairs=[(b64bytes(x['requestBase64']),[b64bytes(x['responseBase64'])]) for x in phase['arrivalResponseMappings']]
        old=functions['audit_bidirectional_exchange_loss_bytes'](plan,requests,loss['requestDropped'],pairs,loss['responseDropped'])
        assert old['valid'] is True and encode(old)==encode(row['extra']['originalPhaseLossAudit'])
        if label.startswith('identical-request'):
            structure=functions['audit_negotiation_flow_bytes'](plan,flow_raw,api.PLAN_PIN,api.sha(flow_raw))
            assert structure['negotiationFlowAuditValid'] and encode(structure)==encode(row['extra']['originalStructuralAudit'])
        else:
            assert pairs[0][1][0] in [pair[1][0] for pair,dropped in zip(pairs,loss['responseDropped']) if not dropped]
            assert row['extra']['selectedBytesInDeliveredMultiset'] is True
    for branch in ('False','True'):
        good=by_label['reordered-selected-response-delivered-'+branch]['result']
        assert good['phaseEventJoins'][0]['selectedResponseEgressIndex']==1
        assert [r['sourceArrivalIndex'] for r in good['phaseEventJoins'][0]['responseEventRows']]==[1,0]
        assert [r['dropped'] for r in good['phaseEventJoins'][0]['responseEventRows']]==[True,False]
        assert by_label['reordered-selected-response-lost-'+branch]['result']['indexedFlowLossAuditValid'] is False
    history=[]; manifest=json.loads((ROOT/MANIFEST).read_bytes())
    for row in manifest['historyReports']:
        path=ROOT/row['path']; data=path.read_bytes(); assert api.sha(data)==row['sha256']
        old=json.loads(data); pins=old.get('sha256',old.get('artifactsSha256'))
        count=check(pins,path.parent); assert count==row['sourcePinCount']
        history.append(dict(path=row['path'],pins=count,unchanged=True))
    owner=json.loads((ROOT/'outputs/rdinp-v3b0-owner-decision-intake-v2-20260924.json').read_bytes())
    assert run['ownerFlags']=={key:owner[key] for key in ('approved','protocolDecisionFrozen','formalHostRunAllowed')}
    assert all(value is False for value in run['ownerFlags'].values())
    index=ROOT/'outputs/6g-rdinp-v0.5-reliability-candidate/PROTOCOL-CONFORMANCE-INDEX-v28-20261008.md'
    pins={file.relative_to(ROOT).as_posix():api.sha(file.read_bytes()) for file in HERE.iterdir() if file.is_file()}
    pins[index.relative_to(ROOT).as_posix()]=api.sha(index.read_bytes())
    validation=dict(recordVersion='RDINP-V05-INDEXED-FLOW-LOSS-SAVED-VALIDATION-V1-CANDIDATE', qualificationStatus=api.Q,
        recordedAtUtc=datetime.now(timezone.utc).isoformat(), valid=True, verifiedSavedRecords=41,acceptedRecords=8,rejectedRecords=33,
        controlledReadDriftCount=8,verifiedActualHelperCalls=55,checkedSourcePins=257,priorValidationCount=len(PRIOR_VALIDATIONS),
        historicalReportsUnchanged=history,artifactsAndIndexSha256=pins,ownerFlags=run['ownerFlags'],qualification=report['qualification'],
        originalUnitSuitesRunByThisValidator=0,processesStartedByThisValidator=0,remoteOrEndpointObserved=False,completeGoalAchieved=False)
    data=encode(validation)+b'\n'
    with args.validation_output.open('xb') as output: output.write(data)
    print(json.dumps(dict(path=str(args.validation_output.resolve()),sha256=api.sha(data),**validation),sort_keys=True))


if __name__=='__main__': main()
