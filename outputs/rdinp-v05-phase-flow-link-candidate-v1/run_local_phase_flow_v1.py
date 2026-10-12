"""Observe finite local function calls, preserve source pins and exact supplied flow bytes."""
import argparse
import hashlib
import io
import json
import platform
import sys
import time
import unittest
from contextlib import ExitStack
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]


def sha(raw):return hashlib.sha256(raw).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--evidence-output',type=Path,required=True)
    args=parser.parse_args()
    if args.evidence_output.exists():raise FileExistsError('preserve evidence; choose a new version')
    manifest=ROOT/'outputs/rdinp-v3b0-d7-local-regression-candidate-v1/source-manifest-v1-20261008.json'
    raw=manifest.read_bytes()
    if sha(raw)!='6ca46ee795fbc4f1aeef20c72e5d8f8fe3a04240e180b5921b7e0f4e3aa6a7d1':raise ValueError('preservation manifest pin drift')
    expected=dict(json.loads(raw)['sourcePins']);expected[manifest.relative_to(ROOT).as_posix()]=sha(raw)
    for source in HERE.glob('*.py'):expected[source.relative_to(ROOT).as_posix()]=sha(source.read_bytes())
    def snapshot():
        actual={path:sha((ROOT/path).read_bytes()) for path in expected}
        if actual!=expected:raise ValueError('preservation/source pin drift')
        return actual
    before=snapshot()
    import test_phase_flow_link_v1 as tests
    journal=[]
    def observed(name,original):
        def call(plan,data):
            result=original(plan,data)
            hashes=([sha(raw) for raw in data] if name=='audit_request_attempt_wire_history_bytes' else
                [dict(requestWireSha256=sha(raw),responseWireSha256=[sha(r) for r in replies]) for raw,replies in data])
            journal.append(dict(ordinal=len(journal)+1,function=name,planSha256=sha(plan),suppliedByteDigests=hashes,result=result))
            return result
        return call
    stream=io.StringIO();start=time.monotonic()
    with ExitStack() as stack:
        for name in ('audit_request_attempt_wire_history_bytes','audit_arrival_response_mapping_bytes'):
            original=getattr(tests.link.message,name)
            stack.enter_context(patch.object(tests.link.message,name,side_effect=observed(name,original)))
        result=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(tests.PhaseFlowLinkV1Tests))
    after=snapshot()
    records=tests.RECORDS
    counts={name:sum(row['function']==name for row in journal) for name in
        ('audit_request_attempt_wire_history_bytes','audit_arrival_response_mapping_bytes')}
    record=dict(recordVersion='RDINP-V05-PHASE-FLOW-LOCAL-RUN-V1',qualificationStatus=tests.link.Q,
        recordedAtUtc=datetime.now(timezone.utc).isoformat(),pythonVersion=platform.python_version(),command=sys.argv,
        testsRun=result.testsRun,failures=len(result.failures),errors=len(result.errors),skipped=len(result.skipped),
        exitCode=0 if result.wasSuccessful() else 1,durationSeconds=round(time.monotonic()-start,6),terminalText=stream.getvalue(),
        sourceSha256Before=before,sourceSha256After=after,sourceHashesUnchanged=before==after,
        suppliedFlowRecords=records,actualPreservedAuditorCalls=journal,preservedAuditorCallCounts=counts,
        wrapperDelegatesToActualOriginalFunctions=True,independentImplementationComparison=False,
        realEndpointOrCaptureObserved=False,observationsAreScientificSamples=False,productionSchemaOrEnumChanged=False,
        originalProtocolSourceModified=False,remoteOrEndpointRun=False,fullProtocolQualified=False)
    data=json.dumps(record,sort_keys=True,separators=(',',':')).encode()+b'\n'
    with args.evidence_output.open('xb') as output:output.write(data)
    print(json.dumps(dict(path=str(args.evidence_output.resolve()),sha256=sha(data),testsRun=result.testsRun,
        errors=len(result.errors),failures=len(result.failures),skipped=len(result.skipped),exitCode=record['exitCode'],
        durationSeconds=record['durationSeconds'],sourcePins=len(before),flowRecords=len(records),
        acceptedFlows=sum(r['result']['flowAuditValid'] for r in records),rejectedFlows=sum(not r['result']['flowAuditValid'] for r in records),
        originalFunctionCalls=counts,terminalText=stream.getvalue()),sort_keys=True))
    return record['exitCode']


if __name__=='__main__':raise SystemExit(main())
