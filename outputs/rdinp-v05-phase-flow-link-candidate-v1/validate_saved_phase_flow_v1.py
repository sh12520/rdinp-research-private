"""Read-only recomputation of saved caller bytes and original-function results, not capture proof."""
import ast
import base64
import json
import re
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
import phase_flow_link_v1 as link

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]


def check_pins(pins,base=ROOT,substitutions=None):
    substitutions={} if substitutions is None else substitutions
    for path,digest in pins.items():
        target=(ROOT/substitutions[path]) if path in substitutions else ((ROOT/path) if path.startswith('outputs/') else (base/path))
        assert link.sha(target.read_bytes())==digest,path
    return len(pins)


def main():
    report=json.loads((HERE/'test-report-v1-20261008.json').read_bytes())
    check_pins(report['sha256'])
    raw=(ROOT/report['finalRun']['path']).read_bytes();assert link.sha(raw)==report['finalRun']['sha256']
    run=json.loads(raw)
    assert (run['testsRun'],run['failures'],run['errors'],run['skipped'],run['exitCode'])==(10,0,0,0,0)
    assert run['sourceSha256Before']==run['sourceSha256After'] and run['sourceHashesUnchanged'] is True
    number=check_pins(run['sourceSha256Before']);assert number==192
    assert all(value is False for value in report['qualification'].values())
    old=json.loads((ROOT/report['preservedCheckpoint']['path']).read_bytes())
    assert old['sourceSha256Before']==old['sourceSha256After']
    old_number=check_pins(old['sourceSha256Before'],substitutions=report['preservedCheckpoint']['sourceSubstitutions'])
    plan=(link.V05/'examples/b2-four-phase-shared-clock-candidate.json').read_bytes()
    assert link.sha(plan)==link.PLAN_PIN
    records=run['suppliedFlowRecords'];assert len(records)==32
    accepted=0;controls=0;byte_lookup={}
    def remember(value):
        try:message=link.exact_b64(value)
        except (ValueError,TypeError):return
        digest=link.sha(message)
        if digest in byte_lookup:assert byte_lookup[digest]==message
        byte_lookup[digest]=message
    original=Path.read_bytes
    for item in records:
        raw=base64.b64decode(item['flowBase64'],validate=True)
        assert base64.b64encode(raw).decode()==item['flowBase64'] and link.sha(raw)==item['flowSha256']
        flow=json.loads(raw)
        if item['label'].startswith('synthetic-dependency-byte-drift-'):
            name=item['label'].removeprefix('synthetic-dependency-byte-drift-')
            assert name in link.DEPENDENCIES;target=(link.V05/name).resolve()
            def controlled(path):
                value=original(path);return value+b' ' if path.resolve()==target else value
            with patch.object(Path,'read_bytes',controlled):result=link.audit_phase_flow_bytes(plan,raw,link.PLAN_PIN,link.sha(raw))
            controls+=1
        else:result=link.audit_phase_flow_bytes(plan,raw,link.PLAN_PIN,link.sha(raw))
        assert result==item['result'],item['label']
        assert all(result[f] is False for f in link.FALSE)
        if result['flowAuditValid']:
            accepted+=1
            assert result['requestEgressCount']==len(flow['initiatorEgress'])
            assert result['suppliedArrivalCount']==result['responseEgressCount']==len(flow['arrivalResponseMappings'])==len(flow['responderEgress'])
            assert result['suppliedEndpointDatagrams']==len(flow['initiatorEgress'])+len(flow['responderEgress'])
            assert result['auditorDependencySha256']==link.DEPENDENCIES
        for value in flow.get('initiatorEgress',[]):remember(value)
        for entry in flow.get('arrivalResponseMappings',[]):
            for field in ('requestBase64','responseBase64'):remember(entry.get(field))
        for entry in flow.get('responderEgress',[]):remember(entry.get('responseBase64'))
    assert (accepted,len(records)-accepted,controls)==(7,25,5)
    counter=next(r for r in records if r['label']=='mixed-operation-original-mapping-accepts')
    assert counter['originalArrivalMappingAudit']['valid'] is True and counter['result']['flowAuditValid'] is False
    journal=run['actualPreservedAuditorCalls'];assert len(journal)==36
    counts={name:0 for name in ('audit_request_attempt_wire_history_bytes','audit_arrival_response_mapping_bytes')}
    for ordinal,row in enumerate(journal,1):
        assert row['ordinal']==ordinal and row['planSha256']==link.PLAN_PIN
        name=row['function'];assert name in counts;counts[name]+=1
        if name=='audit_request_attempt_wire_history_bytes':
            args=[byte_lookup[digest] for digest in row['suppliedByteDigests']]
        else:
            args=[(byte_lookup[entry['requestWireSha256']],[byte_lookup[d] for d in entry['responseWireSha256']]) for entry in row['suppliedByteDigests']]
        assert getattr(link.message,name)(plan,args)==row['result']
    assert counts==run['preservedAuditorCallCounts']==report['finalRun']['actualOriginalFunctionCalls']
    assert counts==dict(audit_request_attempt_wire_history_bytes=20,audit_arrival_response_mapping_bytes=16)
    tree=ast.parse((HERE/'test_phase_flow_link_v1.py').read_text(encoding='utf-8'))
    methods=[n.name for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')]
    assert len(methods)==10
    previous=json.loads((ROOT/'outputs/rdinp-v05-commit-lease-tail-audit-candidate-v1/validation-v1-20261008.json').read_bytes())
    previous_number=check_pins(previous['artifactsAndIndexSha256']);assert previous_number==10
    domain=json.loads((ROOT/'outputs/rdinp-v3b0-v05-domain-compatibility-candidate-v1/validation-v1-20261008.json').read_bytes())
    domain_number=check_pins(domain['artifactsAndIndexSha256']);assert domain_number==14
    manifest=json.loads((ROOT/'outputs/rdinp-v3b0-d7-local-regression-candidate-v1/source-manifest-v1-20261008.json').read_bytes())
    history=[]
    for entry in manifest['historyReports']:
        path=ROOT/entry['path'];assert link.sha(path.read_bytes())==entry['sha256']
        value=json.loads(path.read_bytes());pins=value.get('sha256',value.get('artifactsSha256'))
        count=check_pins(pins,path.parent);assert count==entry['sourcePinCount']
        history.append(dict(path=entry['path'],pins=count,unchanged=True))
    owner=json.loads((ROOT/'outputs/rdinp-v3b0-owner-decision-intake-v2-20260924.json').read_bytes())
    flags={f:owner[f] for f in ('approved','protocolDecisionFrozen','formalHostRunAllowed')}
    assert all(value is False for value in flags.values())
    index=ROOT/'outputs/6g-rdinp-v0.5-reliability-candidate/PROTOCOL-CONFORMANCE-INDEX-v24-20261008.md'
    links=[]
    for doc in (HERE/'README.md',index):
        for target in re.findall(r'\]\(([^)]+)\)',doc.read_text(encoding='utf-8')):
            path=(doc.parent/target).resolve();assert path.is_file(),target;links.append(path.relative_to(ROOT).as_posix())
    artifacts={path.relative_to(ROOT).as_posix():link.sha(path.read_bytes()) for path in HERE.rglob('*') if path.is_file() and path.name!='validation-v1-20261008.json'}
    artifacts[index.relative_to(ROOT).as_posix()]=link.sha(index.read_bytes())
    result=dict(recordVersion='RDINP-V05-PHASE-FLOW-POSTSAVE-VALIDATION-V1',validatedAtUtc=datetime.now(timezone.utc).isoformat(),
        qualificationStatus=link.Q,passed=True,errors=[],sourcePinsVerified=number,checkpointPinsVerifiedWithOriginalSourceSnapshots=old_number,
        completeFlowRecordsRecomputed=32,acceptedFlows=7,rejectedFlows=25,syntheticDependencyDriftControlsRecomputed=5,
        originalFunctionJournalResultsRecomputed=counts,originalMixedOperationMappingAcceptanceConfirmed=True,
        testAstMethods=len(methods),previousTailArtifactsVerified=previous_number,previousDomainArtifactsVerified=domain_number,
        historicalPreservationChecks=history,owner=flags,markdownReferences=links,artifactsAndIndexSha256=artifacts,
        fullGoalComplete=False,realEndpointOrCaptureObserved=False,signatureVerified=False,deadlineVerified=False,remoteOrEndpointRun=False)
    print(json.dumps(result,sort_keys=True,separators=(',',':')))


if __name__=='__main__':main()
