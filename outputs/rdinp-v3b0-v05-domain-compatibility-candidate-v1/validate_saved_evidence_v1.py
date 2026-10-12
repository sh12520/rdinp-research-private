"""Read-only post-save verification; does not rerun suites or assert host evidence."""
import ast
import base64
import hashlib
import json
import re
from datetime import datetime,timezone
from pathlib import Path
import domain_compatibility_v1 as domain

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]


def sha(raw):return hashlib.sha256(raw).hexdigest()


def read(path):return json.loads((ROOT/path).read_bytes())


def check_pins(pins,base=ROOT):
    for path,digest in pins.items():
        source=(ROOT/path) if path.startswith('outputs/') else (base/path)
        assert source.is_file(),path
        assert sha(source.read_bytes())==digest,path
    return len(pins)


def main():
    run_raw=(HERE/'local-run-v2-20261008.json').read_bytes()
    run=json.loads(run_raw);report=json.loads((HERE/'test-report-v1-20261008.json').read_bytes())
    assert report['finalRun']['sha256']==sha(run_raw)
    assert (run['testsRun'],run['failures'],run['errors'],run['skipped'],run['exitCode'])==(10,0,0,0,0)
    assert run['durationSeconds']==report['finalRun']['durationSeconds']
    assert run['sourceSha256Before']==run['sourceSha256After']
    assert run['sourceHashesUnchanged'] is True
    run_pins=check_pins(run['sourceSha256Before'])
    assert run_pins==193
    report_pins=check_pins(report['sha256'])
    assert all(value is False for value in report['qualification'].values())
    assert report['ownerDecision']['selected'] is None
    assert run['observationsAreScientificSamples'] is False
    assert run['domainApprovalRecorded'] is False and run['protocolJoinCompleted'] is False
    tree=ast.parse((HERE/'test_domain_compatibility_v1.py').read_text(encoding='utf-8'))
    methods=[node.name for node in ast.walk(tree) if isinstance(node,ast.FunctionDef) and node.name.startswith('test_')]
    assert len(methods)==10
    calls=run['actualSubprocessRecords'];assert len(calls)==23
    decoded=[]
    for ordinal,row in enumerate(calls,1):
        assert row['ordinal']==ordinal
        for field in ('input','stdout','stderr'):
            raw=base64.b64decode(row[field+'Base64'],validate=True)
            assert base64.b64encode(raw).decode('ascii')==row[field+'Base64']
            assert sha(raw)==row[field+'Sha256']
        if row['kind']=='inline-parser-pin-control':
            assert row['exitCode']==0 and raw==b''
            assert base64.b64decode(row['stdoutBase64'])==b'strict parser byte pin drift'
            decoded.append(None)
        else:
            value=json.loads(base64.b64decode(row['stdoutBase64']))
            decoded.append(value)
            valid=value['sourceAuditValid'] if row['kind']=='domain-cli' else value['valid']
            assert row['exitCode']==(0 if valid else 1)
            if row['kind']=='domain-cli':
                assert all(value[f] is False for f in domain.FALSE)
                for field in ('sourceAuditValid','directJoinSupported'):assert row[field] is value[field]
            else:
                assert row['missingEvidence'] is value['missingEvidence'] is False
                assert row['valid'] is value['valid']
                if valid:
                    assert value['independentBlockBytesCompared'] is True
                    assert value['block']['result']=='SYNTHETIC_PASS'
                else:assert any('family' in error for error in value['errors'])
    pairs=list(zip(calls,decoded))
    domains=[(r,v) for r,v in pairs if r['kind']=='domain-cli']
    blocks=[(r,v) for r,v in pairs if r['kind']=='existing-block-cli']
    counts=dict(domainCli=len(domains),existingBlockCli=len(blocks),
        inlineParserPinControls=sum(r['kind']=='inline-parser-pin-control' for r in calls),
        sourceAuditsValidButJoinUnsupported=sum(v['sourceAuditValid'] is True and v['directJoinSupported'] is False for r,v in domains),
        rejectedDomainInputs=sum(v['sourceAuditValid'] is False for r,v in domains),
        unchangedB0PositiveControls=sum(v['valid'] is True for r,v in blocks),
        schemaValidRenamedFamiliesRejected=sum(v['valid'] is False for r,v in blocks))
    assert counts==run['processCounts']==report['finalRun']['processCounts']
    assert counts==dict(domainCli=17,existingBlockCli=5,inlineParserPinControls=1,
        sourceAuditsValidButJoinUnsupported=1,rejectedDomainInputs=16,
        unchangedB0PositiveControls=1,schemaValidRenamedFamiliesRejected=4)
    assert len({r['inputSha256'] for r,v in blocks if not v['valid']})==2
    audit=json.loads((HERE/'domain-audit-v1-20261008.json').read_bytes())
    assert audit==domain.audit_current_sources()
    positive=[(r,v) for r,v in domains if v['sourceAuditValid']]
    assert len(positive)==1 and positive[0][1]==audit
    assert base64.b64decode(positive[0][0]['stdoutBase64'])==json.dumps(audit,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
    assert audit['commonWireMessageTypes']==[] and audit['directJoinSupported'] is False
    prior=read('outputs/rdinp-v3b0-d7-local-regression-candidate-v1/validation-v1-20261008.json')
    prior_artifacts=check_pins(prior['artifactsAndIndexSha256'])
    manifest=read('outputs/rdinp-v3b0-d7-local-regression-candidate-v1/source-manifest-v1-20261008.json')
    history=[]
    for item in manifest['historyReports']:
        assert sha((ROOT/item['path']).read_bytes())==item['sha256']
        old=read(item['path']);pins=old.get('sha256',old.get('artifactsSha256'))
        assert pins is not None
        number=check_pins(pins,(ROOT/item['path']).parent);assert number==item['sourcePinCount']
        history.append(dict(path=item['path'],pins=number,unchanged=True))
    owner=read('outputs/rdinp-v3b0-owner-decision-intake-v2-20260924.json')
    owner_flags={f:owner[f] for f in ('approved','protocolDecisionFrozen','formalHostRunAllowed')}
    assert all(value is False for value in owner_flags.values())
    failure=json.loads((HERE/'validation-development-failure-v1-20261008.json').read_bytes())
    snapshot=failure['validatorSourceSnapshot']
    assert sha(base64.b64decode(snapshot['sourceBase64'],validate=True))==snapshot['sourceSha256']
    documents=[HERE/'README.md',HERE/'OWNER-DOMAIN-DECISION-v1-20261008.md',
        ROOT/'outputs/6g-rdinp-v0.5-reliability-candidate/PROTOCOL-CONFORMANCE-INDEX-v22-20261008.md']
    links=[]
    for doc in documents:
        for target in re.findall(r'\]\(([^)]+)\)',doc.read_text(encoding='utf-8')):
            path=(doc.parent/target).resolve();assert path.is_file(),target
            links.append(path.relative_to(ROOT).as_posix())
    artifacts={p.relative_to(ROOT).as_posix():sha(p.read_bytes()) for p in HERE.iterdir() if p.is_file() and p.name!='validation-v1-20261008.json'}
    index=documents[-1];artifacts[index.relative_to(ROOT).as_posix()]=sha(index.read_bytes())
    result=dict(recordVersion='RDINP-DOMAIN-POSTSAVE-VALIDATION-V1-20261008',
        validatedAtUtc=datetime.now(timezone.utc).isoformat(),qualificationStatus=domain.Q,passed=True,errors=[],
        runPinsVerified=run_pins,reportPinsVerified=report_pins,previousArtifactsVerified=prior_artifacts,
        completeSubprocessByteStreamsVerified=len(calls),actualProcessCountsRecomputed=counts,
        sourceAuditFullPythonNodeBytesEqual=True,testAstMethods=len(methods),distinctRenamedBlockInputs=2,
        historicalPreservationChecks=history,markdownReferences=links,owner=owner_flags,
        artifactsAndIndexSha256=artifacts,fullGoalComplete=False,protocolJoinCompleted=False,
        remoteOrEndpointRun=False,scientificSamplesAsserted=False)
    print(json.dumps(result,sort_keys=True,separators=(',',':')))


if __name__=='__main__':main()
