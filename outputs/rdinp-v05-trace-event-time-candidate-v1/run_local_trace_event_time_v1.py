"""New finite timeline suite and full original-helper byte journals, exclusive-create."""
import argparse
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
OLD=ROOT/'outputs/rdinp-v05-indexed-flow-loss-candidate-v1'
sys.path.insert(0,str(OLD))
from run_local_indexed_loss_v1 import preserved_pins,pack
PRIOR={
    'rdinp-v05-indexed-flow-loss-candidate-v1':'edefedd08bf843cf2893c6112a7148b8ebd1cba68cd5e252728c1bb6b9d1a140',
    'rdinp-v05-indexed-loss-node-candidate-v1':'1026df2daa44e750a422a81e3ddc6b21fcbc1af67e466829f487e186aabede0f'}


def pins(sha):
    expected=preserved_pins(sha)
    for directory,pin in PRIOR.items():
        name='outputs/'+directory+'/validation-v1-20261008.json';raw=(ROOT/name).read_bytes();assert sha(raw)==pin
        expected.update(json.loads(raw)['artifactsAndIndexSha256']);expected[name]=pin
    return expected


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--evidence-output',type=Path,required=True)
    args=parser.parse_args()
    if args.evidence_output.exists():raise FileExistsError('preserve evidence: choose new version')
    import test_trace_event_time_v1 as tests
    sha=tests.api.sha;expected=pins(sha)
    for file in HERE.iterdir():
        if file.suffix=='.py':expected[file.relative_to(ROOT).as_posix()]=sha(file.read_bytes())
    def snapshot():
        actual={name:sha((ROOT/name).read_bytes()) for name in expected};assert actual==expected
        return actual
    before=snapshot();journal=[]
    def observe(name,original):
        def call(*args):
            row=dict(ordinal=len(journal)+1,function=name,suppliedArguments=pack(args,tests.b64));journal.append(row)
            try:result=original(*args);row['result']=result;return result
            except ValueError as exc:row['raisedValueError']=str(exc);raise
        return call
    start=time.monotonic();stream=io.StringIO()
    with ExitStack() as stack:
        stack.enter_context(patch.object(tests.api.loss_api,'audit_indexed_flow_loss_bytes',side_effect=observe('audit_indexed_flow_loss_bytes',tests.api.loss_api.audit_indexed_flow_loss_bytes)))
        stack.enter_context(patch.object(tests.api.trace_api,'audit_trace_transcript_attempt_histories_bytes',side_effect=observe('audit_trace_transcript_attempt_histories_bytes',tests.api.trace_api.audit_trace_transcript_attempt_histories_bytes)))
        result=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(tests.TraceEventTimeTests))
    after=snapshot();owner=json.loads((ROOT/'outputs/rdinp-v3b0-owner-decision-intake-v2-20260924.json').read_bytes())
    flags={key:owner[key] for key in ('approved','protocolDecisionFrozen','formalHostRunAllowed')};assert all(value is False for value in flags.values())
    record=dict(recordVersion='RDINP-V05-TRACE-EVENT-TIME-LOCAL-RUN-V1-CANDIDATE',qualificationStatus=tests.api.Q,
        recordedAtUtc=datetime.now(timezone.utc).isoformat(),pythonVersion=platform.python_version(),command=sys.argv,
        testsRun=result.testsRun,failures=len(result.failures),errors=len(result.errors),skipped=len(result.skipped),
        exitCode=0 if result.wasSuccessful() else 1,durationSeconds=round(time.monotonic()-start,6),terminalText=stream.getvalue(),
        sourceSha256Before=before,sourceSha256After=after,sourceHashesUnchanged=before==after,
        suppliedTimelineRecords=tests.RECORDS,actualHelperCalls=journal,
        helperCallCounts={name:sum(row['function']==name for row in journal) for name in ('audit_indexed_flow_loss_bytes','audit_trace_transcript_attempt_histories_bytes')},
        originalFunctionsActuallyDelegated=True,independentNodeTimelineComparison=False,originalUnitSuitesRun=0,ownerFlags=flags,
        actualNetworkOrEndpointObserved=False,productionSchemaOrEnumModified=False,fullProtocolQualified=False)
    raw=tests.encode(record)+b'\n'
    with args.evidence_output.open('xb') as output:output.write(raw)
    print(json.dumps(dict(path=str(args.evidence_output.resolve()),sha256=sha(raw),testsRun=result.testsRun,
        failures=len(result.failures),errors=len(result.errors),skipped=len(result.skipped),exitCode=record['exitCode'],
        durationSeconds=record['durationSeconds'],sourcePins=len(before),records=len(tests.RECORDS),
        accepted=sum(row['result']['traceEventTimeAuditValid'] for row in tests.RECORDS),helperCallCounts=record['helperCallCounts'],terminalText=stream.getvalue()),sort_keys=True))
    return record['exitCode']


if __name__=='__main__':raise SystemExit(main())
