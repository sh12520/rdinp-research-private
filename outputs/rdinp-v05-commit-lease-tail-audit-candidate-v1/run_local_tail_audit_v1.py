"""Execute only seven bounded SQLite-tail unit tests; exclusively save generated evidence."""
import argparse
import base64
import hashlib
import io
import json
import platform
import sys
import time
import unittest
from datetime import datetime,timezone
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]


def sha(raw):return hashlib.sha256(raw).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence-output',type=Path,required=True)
    args=parser.parse_args()
    if args.evidence_output.exists():raise FileExistsError('preserve existing evidence; choose new version')
    manifest_path=ROOT/'outputs/rdinp-v3b0-d7-local-regression-candidate-v1/source-manifest-v1-20261008.json'
    raw=manifest_path.read_bytes()
    if sha(raw)!='6ca46ee795fbc4f1aeef20c72e5d8f8fe3a04240e180b5921b7e0f4e3aa6a7d1':
        raise ValueError('historical preservation manifest pin drift')
    expected=dict(json.loads(raw)['sourcePins'])
    expected[manifest_path.relative_to(ROOT).as_posix()]=sha(raw)
    for path in HERE.glob('*.py'):expected[path.relative_to(ROOT).as_posix()]=sha(path.read_bytes())
    def snapshot():
        current={path:sha((ROOT/path).read_bytes()) for path in expected}
        if current!=expected:raise ValueError('source/preservation pin drift')
        return current
    before=snapshot()
    import test_commit_tail_v1 as tests
    stream=io.StringIO();start=time.monotonic()
    result=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(tests.CommitLeaseTailV1Tests))
    after=snapshot()
    observations=tests.OBSERVATIONS
    record=dict(recordVersion='RDINP-V05-COMMIT-TAIL-LOCAL-RUN-V1',qualificationStatus=tests.audit.Q,
        recordedAtUtc=datetime.now(timezone.utc).isoformat(),pythonVersion=platform.python_version(),sqliteVersion=tests.fixture.sqlite3.sqlite_version,
        command=sys.argv,testsRun=result.testsRun,failures=len(result.failures),errors=len(result.errors),skipped=len(result.skipped),
        exitCode=0 if result.wasSuccessful() else 1,durationSeconds=round(time.monotonic()-start,6),terminalText=stream.getvalue(),
        sourceSha256Before=before,sourceSha256After=after,sourceHashesUnchanged=before==after,
        syntheticSqliteObservations=observations,observationsAreScientificSamples=False,
        fullProtocolQualified=False,resourceLeaseProven=False,hostTimingQualified=False,parametersFrozen=False,
        originalProtocolSourceModified=False,remoteOrEndpointRun=False,productionSchemaOrEnumChanged=False)
    data=json.dumps(record,sort_keys=True,separators=(',',':')).encode()+b'\n'
    with args.evidence_output.open('xb') as output:output.write(data)
    print(json.dumps(dict(path=str(args.evidence_output.resolve()),sha256=sha(data),testsRun=result.testsRun,
        errors=len(result.errors),failures=len(result.failures),skipped=len(result.skipped),exitCode=record['exitCode'],
        durationSeconds=record['durationSeconds'],sourcePins=len(before),observations=len(observations),
        counterexamples=sum(r['audit'].get('durableCommitCompletedStrictlyBeforeExpiry') is False for r in observations),
        terminalText=stream.getvalue()),sort_keys=True))
    return record['exitCode']


if __name__=='__main__':raise SystemExit(main())
