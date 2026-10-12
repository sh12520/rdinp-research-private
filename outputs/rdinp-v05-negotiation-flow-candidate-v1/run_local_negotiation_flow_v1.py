"""Observe only this new finite composition suite, preserve complete caller record bytes and actual helper outputs."""
import argparse
import io
import json
import platform
import sys
import time
import unittest
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--evidence-output', type=Path, required=True)
    args = parser.parse_args()
    if args.evidence_output.exists(): raise FileExistsError('preserve evidence; choose a new version')
    import test_negotiation_flow_v1 as tests
    sha = tests.api.sha
    manifest = ROOT/'outputs/rdinp-v3b0-d7-local-regression-candidate-v1/source-manifest-v1-20261008.json'
    raw = manifest.read_bytes(); assert sha(raw) == '6ca46ee795fbc4f1aeef20c72e5d8f8fe3a04240e180b5921b7e0f4e3aa6a7d1'
    expected = dict(json.loads(raw)['sourcePins']); expected[manifest.relative_to(ROOT).as_posix()] = sha(raw)
    previous_path = ROOT/'outputs/rdinp-v05-phase-flow-node-candidate-v1/validation-v1-20261008.json'
    previous_raw = previous_path.read_bytes(); assert sha(previous_raw) == 'eb6291f2330c563563b5cd17c895d015f4885d287402d91e6399dea11c09f64e'
    expected.update(json.loads(previous_raw)['artifactsAndIndexSha256'])
    expected[previous_path.relative_to(ROOT).as_posix()] = sha(previous_raw)
    for file in HERE.iterdir():
        if file.suffix in ('.py', '.json'): expected[file.relative_to(ROOT).as_posix()] = sha(file.read_bytes())
    def snapshot():
        actual = {name:sha((ROOT/name).read_bytes()) for name in expected}
        assert actual == expected
        return actual
    before = snapshot(); journal = []
    def observe(name, original):
        def call(*args):
            value = original(*args)
            if name == 'audit_phase_flow_bytes': supplied = dict(planSha256=sha(args[0]), flowSha256=sha(args[1]))
            else: supplied = dict(planSha256=sha(args[0]), pairs=[dict(requestWireSha256=sha(q), responseWireSha256=sha(r)) for q,r in args[1]])
            journal.append(dict(ordinal=len(journal)+1, function=name, supplied=supplied, result=value))
            return value
        return call
    start = time.monotonic(); stream = io.StringIO()
    with ExitStack() as stack:
        stack.enter_context(patch.object(tests.api.phase_link, 'audit_phase_flow_bytes', side_effect=observe('audit_phase_flow_bytes', tests.api.phase_link.audit_phase_flow_bytes)))
        stack.enter_context(patch.object(tests.api.phase_link.message, 'audit_complete_transcript_bytes', side_effect=observe('audit_complete_transcript_bytes', tests.api.phase_link.message.audit_complete_transcript_bytes)))
        result = unittest.TextTestRunner(stream=stream, verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(tests.NegotiationFlowTests))
    after = snapshot()
    owner = json.loads((ROOT/'outputs/rdinp-v3b0-owner-decision-intake-v2-20260924.json').read_bytes())
    flags = {field:owner[field] for field in ('approved', 'protocolDecisionFrozen', 'formalHostRunAllowed')}
    assert all(value is False for value in flags.values())
    record = dict(recordVersion='RDINP-V05-NEGOTIATION-FLOW-LOCAL-RUN-V1-CANDIDATE', qualificationStatus=tests.api.Q,
        recordedAtUtc=datetime.now(timezone.utc).isoformat(), pythonVersion=platform.python_version(), command=sys.argv,
        testsRun=result.testsRun, failures=len(result.failures), errors=len(result.errors), skipped=len(result.skipped),
        exitCode=0 if result.wasSuccessful() else 1, durationSeconds=round(time.monotonic()-start, 6), terminalText=stream.getvalue(),
        sourceSha256Before=before, sourceSha256After=after, sourceHashesUnchanged=before==after,
        suppliedNegotiationFlowRecords=tests.RECORDS, actualHelperCalls=journal,
        helperCallCounts={name:sum(r['function']==name for r in journal) for name in ('audit_phase_flow_bytes','audit_complete_transcript_bytes')},
        originalFunctionsActuallyDelegated=True, independentNodeComparison=False, ownerFlags=flags,
        actualNetworkOrEndpointObserved=False, productionSchemaOrEnumModified=False, fullProtocolQualified=False)
    data = tests.encode(record)+b'\n'
    with args.evidence_output.open('xb') as output: output.write(data)
    print(json.dumps(dict(path=str(args.evidence_output.resolve()), sha256=sha(data), testsRun=result.testsRun,
        failures=len(result.failures), errors=len(result.errors), skipped=len(result.skipped), exitCode=record['exitCode'],
        durationSeconds=record['durationSeconds'], sourcePins=len(before), recordCount=len(tests.RECORDS),
        acceptedRecords=sum(r['result']['negotiationFlowAuditValid'] for r in tests.RECORDS), helperCallCounts=record['helperCallCounts'],
        terminalText=stream.getvalue()), sort_keys=True))
    return record['exitCode']


if __name__ == '__main__': raise SystemExit(main())
