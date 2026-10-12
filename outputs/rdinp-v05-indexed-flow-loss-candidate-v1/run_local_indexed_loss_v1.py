"""Only the new indexed-loss finite unit suite; exclusive-create full byte evidence."""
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
MANIFEST = 'outputs/rdinp-v3b0-d7-local-regression-candidate-v1/source-manifest-v1-20261008.json'
MANIFEST_PIN = '6ca46ee795fbc4f1aeef20c72e5d8f8fe3a04240e180b5921b7e0f4e3aa6a7d1'
PRIOR_VALIDATIONS = {
    'rdinp-v05-negotiation-flow-node-candidate-v1':'a71bce71b5430a27b12364e48eceaca26dcdeef70a2b968ad689edb0f504f62e',
    'rdinp-v05-negotiation-flow-candidate-v1':'c9660ca8f76541df5aa35d47e541523e79ecd6147c56e680b3a49816ae32df6f',
    'rdinp-v05-phase-flow-node-candidate-v1':'eb6291f2330c563563b5cd17c895d015f4885d287402d91e6399dea11c09f64e',
    'rdinp-v05-phase-flow-link-candidate-v1':'a0cc7932b54805cd685d9cd03e9657d7a102764711bb1e113d4cfefbcbe0ea28',
    'rdinp-v05-commit-lease-tail-audit-candidate-v1':'65abd200918e8f17bedac5a8eaa7f39eb8ac642126dc6f4ba54e7a8f09124369',
    'rdinp-v3b0-v05-domain-compatibility-candidate-v1':'5afa7dfe944967516a2b95cd0a7fa76e918540851fe022bbe38fa333d16296f9'}


def preserved_pins(sha):
    raw = (ROOT/MANIFEST).read_bytes(); assert sha(raw) == MANIFEST_PIN
    result = dict(json.loads(raw)['sourcePins']); result[MANIFEST] = MANIFEST_PIN
    for directory, pin in PRIOR_VALIDATIONS.items():
        path = 'outputs/'+directory+'/validation-v1-20261008.json'
        data = (ROOT/path).read_bytes(); assert sha(data) == pin
        result.update(json.loads(data)['artifactsAndIndexSha256']); result[path] = pin
    return result


def pack(value, b64):
    if type(value) is bytes: return dict(bytesBase64=b64(value))
    if type(value) in (list, tuple): return [pack(x,b64) for x in value]
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--evidence-output', required=True, type=Path)
    args = parser.parse_args()
    if args.evidence_output.exists(): raise FileExistsError('preserve evidence: choose new version')
    import test_indexed_flow_loss_v1 as tests
    sha = tests.api.sha; expected = preserved_pins(sha)
    for file in HERE.iterdir():
        if file.suffix == '.py': expected[file.relative_to(ROOT).as_posix()] = sha(file.read_bytes())
    def snapshot():
        actual = {name:sha((ROOT/name).read_bytes()) for name in expected}; assert actual == expected
        return actual
    before = snapshot(); journal = []
    def observe(name, original):
        def call(*args):
            row = dict(ordinal=len(journal)+1, function=name, suppliedArguments=pack(args, tests.b64)); journal.append(row)
            try:
                value = original(*args); row['result'] = value
                return value
            except ValueError as exc:
                row['raisedValueError'] = str(exc); raise
        return call
    start = time.monotonic(); stream = io.StringIO()
    with ExitStack() as stack:
        stack.enter_context(patch.object(tests.api.flow_api, 'audit_negotiation_flow_bytes', side_effect=observe('audit_negotiation_flow_bytes', tests.api.flow_api.audit_negotiation_flow_bytes)))
        stack.enter_context(patch.object(tests.api.loss_api, 'audit_bidirectional_exchange_loss_bytes', side_effect=observe('audit_bidirectional_exchange_loss_bytes', tests.api.loss_api.audit_bidirectional_exchange_loss_bytes)))
        result = unittest.TextTestRunner(stream=stream, verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(tests.IndexedLossTests))
    after = snapshot()
    owner = json.loads((ROOT/'outputs/rdinp-v3b0-owner-decision-intake-v2-20260924.json').read_bytes())
    flags = {key:owner[key] for key in ('approved','protocolDecisionFrozen','formalHostRunAllowed')}
    assert all(x is False for x in flags.values())
    record = dict(recordVersion='RDINP-V05-INDEXED-FLOW-LOSS-LOCAL-RUN-V1-CANDIDATE', qualificationStatus=tests.api.Q,
        recordedAtUtc=datetime.now(timezone.utc).isoformat(), pythonVersion=platform.python_version(), command=sys.argv,
        testsRun=result.testsRun, failures=len(result.failures), errors=len(result.errors), skipped=len(result.skipped),
        exitCode=0 if result.wasSuccessful() else 1, durationSeconds=round(time.monotonic()-start,6), terminalText=stream.getvalue(),
        sourceSha256Before=before, sourceSha256After=after, sourceHashesUnchanged=before==after,
        suppliedIndexedLossRecords=tests.RECORDS, actualHelperCalls=journal,
        helperCallCounts={name:sum(r['function']==name for r in journal) for name in ('audit_negotiation_flow_bytes','audit_bidirectional_exchange_loss_bytes')},
        originalFunctionsActuallyDelegated=True, independentNodeComparison=False, ownerFlags=flags,
        actualNetworkOrEndpointObserved=False, productionSchemaOrEnumModified=False, originalUnitSuitesRun=0, fullProtocolQualified=False)
    raw = tests.encode(record)+b'\n'
    with args.evidence_output.open('xb') as output: output.write(raw)
    print(json.dumps(dict(path=str(args.evidence_output.resolve()), sha256=sha(raw), testsRun=result.testsRun,
        failures=len(result.failures), errors=len(result.errors), skipped=len(result.skipped), exitCode=record['exitCode'],
        durationSeconds=record['durationSeconds'], sourcePins=len(before), recordCount=len(tests.RECORDS),
        acceptedRecords=sum(r['result']['indexedFlowLossAuditValid'] for r in tests.RECORDS), helperCallCounts=record['helperCallCounts'],
        terminalText=stream.getvalue()), sort_keys=True))
    return record['exitCode']


if __name__ == '__main__': raise SystemExit(main())
