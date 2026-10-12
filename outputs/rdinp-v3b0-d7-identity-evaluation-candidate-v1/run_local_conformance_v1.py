"""Observe actual local subprocess results; emit JSON to stdout, never write evidence files.

Wrapping subprocess.run records real returned bytes, not a mocked process result.
Unittest assertions still run unchanged; all exceptions propagate as test failures.
"""
import hashlib
import io
import json
import subprocess
import time
import unittest
from unittest.mock import patch
import test_raw_bound_evaluation_v1 as tests

def sha(raw):return hashlib.sha256(raw).hexdigest()

def main():
    original=subprocess.run;calls=[]
    def observed(args,*pos,**kw):
        start=time.monotonic();result=original(args,*pos,**kw)
        raw=kw.get("input",b"")
        row={"ordinal":len(calls)+1,"kind":"raw-evaluation-cli" if len(args)==2 else "node-inline-control",
            "inputSha256":sha(raw),"stdoutSha256":sha(result.stdout),"stderrSha256":sha(result.stderr),
            "exitCode":result.returncode,"durationSeconds":round(time.monotonic()-start,6)}
        try:
            output=json.loads(result.stdout)
            if isinstance(output,dict):
                for name in ("valid","allSubmittedBundlesAudited","allSubmittedBundlesRecomputed","completeBlockCount","evaluationSha256","checks"):
                    if name in output:row[name]=output[name]
                if "evaluation" in output:row["evaluationResultCounts"]=output["evaluation"]["resultCounts"]
            elif isinstance(output,list):
                row["negativeControlCount"]=len(output)
                row["allControlsRejected"]=all(x.get("valid") is False and "evaluation" not in x for x in output)
        except (ValueError,KeyError,TypeError):row["jsonSummaryUnavailable"]=True
        calls.append(row);return result
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(tests.RawBoundEvaluationV1Tests)
    log=io.StringIO();start=time.monotonic()
    with patch.object(subprocess,"run",side_effect=observed):
        result=unittest.TextTestRunner(stream=log,verbosity=1).run(suite)
    cli=[c for c in calls if c["kind"]=="raw-evaluation-cli"]
    if not cli or any(c["kind"] not in ("raw-evaluation-cli","node-inline-control") for c in calls):
        raise AssertionError("actual Node CLI observation kind/counter mismatch")
    counts={"rawEvaluationCli":len(cli),"validEvaluations":sum(c.get("valid") is True for c in cli),
        "rejectedNodeInputs":sum(c.get("valid") is False for c in cli),
        "evaluationsWithIncompleteBundles":sum(c.get("allSubmittedBundlesRecomputed") is False for c in cli),
        "inlineControls":len(calls)-len(cli)}
    summary={"recordVersion":"RDINP-D7-RAW-BOUND-EVALUATION-LOCAL-RUN-V1","testsRun":result.testsRun,
        "failures":len(result.failures),"errors":len(result.errors),"skipped":len(result.skipped),
        "durationSeconds":round(time.monotonic()-start,6),"exitCode":0 if result.wasSuccessful() else 1,
        "terminalText":log.getvalue(),"nodeProcesses":len(calls),"processCounts":counts,"actualSubprocessRecords":calls,
        "qualificationStatus":"SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED",
        "observationsAreScientificSamples":False,"remoteOrEndpointRun":False}
    print(json.dumps(summary,sort_keys=True,separators=(",",":")))
    return summary["exitCode"]

if __name__=="__main__":raise SystemExit(main())
