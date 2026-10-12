"""Record actual local subprocess bytes before unittest consumes their results."""
import hashlib
import base64
import argparse
import io
import json
import subprocess
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import test_domain_compatibility_v1 as tests

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
DOM=HERE/'domain_compatibility_node_v1.js'
BLOCK=HERE.parent/'rdinp-v3b0-d7-identity-node-candidate-v1/build_identity_block_node_v1.js'


def sha(raw):return hashlib.sha256(raw).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence-output',type=Path)
    args=parser.parse_args()
    if args.evidence_output is not None and args.evidence_output.exists():
        raise FileExistsError('preserve existing evidence; choose a new versioned path')
    manifest_path=ROOT/'outputs/rdinp-v3b0-d7-local-regression-candidate-v1/source-manifest-v1-20261008.json'
    manifest_raw=manifest_path.read_bytes()
    if sha(manifest_raw)!='6ca46ee795fbc4f1aeef20c72e5d8f8fe3a04240e180b5921b7e0f4e3aa6a7d1':
        raise AssertionError('preservation manifest source pin drift')
    manifest=json.loads(manifest_raw)
    expected=dict(manifest['sourcePins'])
    expected[str(manifest_path.relative_to(ROOT)).replace('\\','/')]=sha(manifest_raw)
    for path in HERE.glob('*.py'):
        expected[path.relative_to(ROOT).as_posix()]=sha(path.read_bytes())
    expected[DOM.relative_to(ROOT).as_posix()]=sha(DOM.read_bytes())
    def snapshot():
        actual={path:sha((ROOT/path).read_bytes()) for path in expected}
        if actual!=expected:raise AssertionError('preserved source drift; do not publish successful run')
        return actual
    before=snapshot()
    original=subprocess.run;calls=[]
    def observed(args,*pos,**kw):
        start=time.monotonic();result=original(args,*pos,**kw)
        kind='UNKNOWN_REAL_PROCESS'
        if len(args)==2:
            path=Path(args[1]).resolve()
            kind='domain-cli' if path==DOM else 'existing-block-cli' if path==BLOCK else kind
        elif len(args)==3 and args[1]=='-e':kind='inline-parser-pin-control'
        row=dict(ordinal=len(calls)+1,kind=kind,exitCode=result.returncode,
            command=list(args),cwd=str(Path(kw.get('cwd',Path.cwd())).resolve()),
            inputBase64=base64.b64encode(kw.get('input',b'')).decode('ascii'),
            stdoutBase64=base64.b64encode(result.stdout).decode('ascii'),
            stderrBase64=base64.b64encode(result.stderr).decode('ascii'),
            inputSha256=sha(kw.get('input',b'')),stdoutSha256=sha(result.stdout),stderrSha256=sha(result.stderr),
            durationSeconds=round(time.monotonic()-start,6))
        try:
            value=json.loads(result.stdout)
            for field in ('sourceAuditValid','valid','directJoinSupported','missingEvidence','independentBlockBytesCompared'):
                if field in value:row[field]=value[field]
            if 'block' in value:row['syntheticMetricResult']=value['block']['result']
        except (ValueError,TypeError):row['nonJsonOutput']=result.stdout.decode('utf-8','replace')
        calls.append(row);return result
    stream=io.StringIO();start=time.monotonic()
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(tests.DomainCompatibilityV1Tests)
    with patch.object(subprocess,'run',side_effect=observed):
        result=unittest.TextTestRunner(stream=stream,verbosity=1).run(suite)
    after=snapshot()
    if any(row['kind']=='UNKNOWN_REAL_PROCESS' for row in calls):
        raise AssertionError('unclassified actual subprocess; do not publish incomplete summary')
    domains=[r for r in calls if r['kind']=='domain-cli'];blocks=[r for r in calls if r['kind']=='existing-block-cli']
    if not domains or not blocks:raise AssertionError('both actual independent runtimes/negative paths required')
    summary=dict(recordVersion='RDINP-B0-V05-DOMAIN-LOCAL-RUN-V1',qualificationStatus=tests.domain.Q,
        testsRun=result.testsRun,failures=len(result.failures),errors=len(result.errors),skipped=len(result.skipped),
        exitCode=0 if result.wasSuccessful() else 1,durationSeconds=round(time.monotonic()-start,6),
        terminalText=stream.getvalue(),actualSubprocessRecords=calls,
        sourceSha256Before=before,sourceSha256After=after,sourceHashesUnchanged=before==after,
        currentCandidatePinsAreMeasuredNotOwnerApproved=True,
        processCounts=dict(domainCli=len(domains),sourceAuditsValidButJoinUnsupported=sum(r.get('sourceAuditValid') is True and r.get('directJoinSupported') is False for r in domains),
            rejectedDomainInputs=sum(r.get('sourceAuditValid') is False for r in domains),
            existingBlockCli=len(blocks),unchangedB0PositiveControls=sum(r.get('valid') is True for r in blocks),
            schemaValidRenamedFamiliesRejected=sum(r.get('valid') is False for r in blocks),
            inlineParserPinControls=sum(r['kind']=='inline-parser-pin-control' for r in calls)),
        observationsAreScientificSamples=False,domainApprovalRecorded=False,productionSchemaOrEnumChanged=False,
        remoteOrEndpointRun=False,protocolJoinCompleted=False)
    encoded=json.dumps(summary,sort_keys=True,separators=(',',':')).encode('utf-8')
    if args.evidence_output is None:
        print(encoded.decode('utf-8'))
    else:
        with args.evidence_output.open('xb') as output:output.write(encoded+b'\n')
        print(json.dumps(dict(evidencePath=str(args.evidence_output.resolve()),evidenceSha256=sha(encoded+b'\n'),
            testsRun=summary['testsRun'],failures=summary['failures'],errors=summary['errors'],skipped=summary['skipped'],
            exitCode=summary['exitCode'],durationSeconds=summary['durationSeconds'],processCounts=summary['processCounts'],
            sourcePinCount=len(before),sourceHashesUnchanged=before==after,qualificationStatus=tests.domain.Q),sort_keys=True))
    return summary['exitCode']


if __name__=='__main__':raise SystemExit(main())
