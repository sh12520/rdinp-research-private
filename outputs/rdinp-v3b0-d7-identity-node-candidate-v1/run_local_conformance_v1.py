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
import test_identity_block_node_v1 as tests

def sha(raw):return hashlib.sha256(raw).hexdigest()

def main():
    original=subprocess.run;calls=[]
    def observed(args,*pos,**kw):
        start=time.monotonic();result=original(args,*pos,**kw)
        raw=kw.get("input",b"")
        row={"ordinal":len(calls)+1,"kind":"raw-block-cli" if len(args)==2 else "node-inline-control",
            "inputSha256":sha(raw),"stdoutSha256":sha(result.stdout),"stderrSha256":sha(result.stderr),
            "exitCode":result.returncode,"durationSeconds":round(time.monotonic()-start,6)}
        try:
            output=json.loads(result.stdout)
            if isinstance(output,dict):
                for name in ("valid","missingEvidence","independentBlockBytesCompared","blockSha256","checks"):
                    if name in output:row[name]=output[name]
                if "block" in output:row["syntheticMetricResult"]=output["block"]["result"]
            elif isinstance(output,list):
                row["negativeControlCount"]=len(output)
                row["allControlsRejected"]=all(x.get("valid") is False and "block" not in x for x in output)
        except (ValueError,KeyError,TypeError):row["jsonSummaryUnavailable"]=True
        calls.append(row);return result
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(tests.IndependentNodeBlockV1Tests)
    log=io.StringIO();start=time.monotonic()
    with patch.object(subprocess,"run",side_effect=observed):
        result=unittest.TextTestRunner(stream=log,verbosity=1).run(suite)
    cli=[c for c in calls if c["kind"]=="raw-block-cli"]
    counts={"rawBlockCli":len(cli),"validBlocks":sum(c.get("valid") is True for c in cli),
        "rejectedInputs":sum(c.get("valid") is False for c in cli),
        "byteIdenticalComparedBlocks":sum(c.get("independentBlockBytesCompared") is True for c in cli),
        "syntheticMetricPass":sum(c.get("syntheticMetricResult")=="SYNTHETIC_PASS" for c in cli),
        "syntheticMetricFail":sum(c.get("syntheticMetricResult")=="SYNTHETIC_FAIL" for c in cli),
        "missingEvidenceRejections":sum(c.get("missingEvidence") is True for c in cli),
        "inlineControls":len(calls)-len(cli)}
    summary={"recordVersion":"RDINP-D7-NODE-LOCAL-RUN-V1","testsRun":result.testsRun,
        "failures":len(result.failures),"errors":len(result.errors),"skipped":len(result.skipped),
        "durationSeconds":round(time.monotonic()-start,6),"exitCode":0 if result.wasSuccessful() else 1,
        "terminalText":log.getvalue(),"nodeProcesses":len(calls),"processCounts":counts,"actualSubprocessRecords":calls,
        "qualificationStatus":"SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED",
        "observationsAreScientificSamples":False,"remoteOrEndpointRun":False}
    print(json.dumps(summary,sort_keys=True,separators=(",",":")))
    return summary["exitCode"]

if __name__=="__main__":raise SystemExit(main())
