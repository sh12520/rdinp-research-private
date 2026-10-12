"""Fixed, read-only local unit regression; stdout evidence, no endpoint or host run.

Each suite uses a separate Python process. No discovery across the workspace,
retry, skip selector, source repair, golden-result substitution or protocol approval.
Private injected controls are explicitly non-evidence and can never set valid=true.
"""
import base64
import hashlib
import importlib
import io
import json
import math
import re
import shutil
import subprocess
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parent.parent
Q = "SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED"
MANIFEST = HERE / "source-manifest-v1-20261008.json"
MANIFEST_SHA = "6ca46ee795fbc4f1aeef20c72e5d8f8fe3a04240e180b5921b7e0f4e3aa6a7d1"
HEX = re.compile(r"[0-9a-f]{64}\Z")
GROUPS = (
    ("raw", "rdinp-v3b0-d7-ledger-identity-candidate-v1", "test_d7_ledger_identity_v1", "D7LedgerIdentityV1Tests", 11),
    ("block", "rdinp-v3b0-d7-identity-block-candidate-v1", "test_d7_identity_block_v1", "D7IdentityBlockV1Tests", 13),
    ("node", "rdinp-v3b0-d7-identity-node-candidate-v1", None, None, 17),
    ("evaluation", "rdinp-v3b0-d7-identity-evaluation-candidate-v1", None, None, 21),
)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def parse(raw):
    if type(raw) is not bytes or len(raw) > 32 * 1024 * 1024:
        raise ValueError("bounded byte JSON required")
    def pairs(values):
        obj = {}
        for key, value in values:
            if key in obj:
                raise ValueError("duplicate JSON key: " + key)
            obj[key] = value
        return obj
    def constant(value):
        raise ValueError("nonfinite JSON: " + value)
    return json.loads(raw.decode("utf-8", errors="strict"), object_pairs_hook=pairs, parse_constant=constant)


def source_path(relative):
    if type(relative) is not str or "\\" in relative or ":" in relative:
        raise ValueError("workspace-relative POSIX path required")
    candidate = (WORKSPACE / relative).resolve()
    if not candidate.is_relative_to(WORKSPACE) or candidate == WORKSPACE:
        raise ValueError("path outside intended workspace")
    return candidate


def source_manifest():
    raw = MANIFEST.read_bytes()
    if sha(raw) != MANIFEST_SHA:
        raise ValueError("source manifest byte pin drift")
    value = parse(raw)
    if value["qualificationStatus"] != Q or value["formalHostRunAllowed"] is not False:
        raise ValueError("manifest qualification promotion")
    if not value["sourcePins"] or len(value["sourcePins"]) != 188:
        raise ValueError("manifest source coverage drift")
    for relative, digest in value["sourcePins"].items():
        source_path(relative)
        if type(digest) is not str or not HEX.fullmatch(digest):
            raise ValueError("invalid source digest")
    return value


def check_pins(pins):
    errors = []
    for relative, expected in pins.items():
        try:
            if sha(source_path(relative).read_bytes()) != expected:
                errors.append("source pin drift: " + relative)
        except (OSError, ValueError) as exc:
            errors.append("source unreadable: " + relative + ": " + str(exc))
    return errors


def node_counts(summary, group):
    rows = summary["actualSubprocessRecords"]
    if type(rows) is not list or not rows or summary["nodeProcesses"] != len(rows):
        raise ValueError("actual Node journal coverage mismatch")
    kind = "raw-block-cli" if group == "node" else "raw-evaluation-cli"
    cli, inline = [], []
    for ordinal, row in enumerate(rows, 1):
        if type(row) is not dict or type(row["ordinal"]) is not int or row["ordinal"] != ordinal:
            raise ValueError("Node journal ordinal mismatch")
        if type(row["exitCode"]) is not int:
            raise ValueError("Node exit code must be an integer")
        for name in ("inputSha256", "stdoutSha256", "stderrSha256"):
            if type(row[name]) is not str or not HEX.fullmatch(row[name]):
                raise ValueError("Node process byte digest missing")
        if type(row["durationSeconds"]) not in (int, float) or not math.isfinite(row["durationSeconds"]) or row["durationSeconds"] < 0:
            raise ValueError("Node duration invalid")
        if row["kind"] == kind:
            if type(row.get("valid")) is not bool or row["exitCode"] != (0 if row["valid"] else 1):
                raise ValueError("actual Node valid/exit mismatch")
            cli.append(row)
        elif row["kind"] == "node-inline-control":
            if row["exitCode"] != 0:
                raise ValueError("actual inline controls failed")
            if "negativeControlCount" in row:
                if type(row["negativeControlCount"]) is not int or row["negativeControlCount"] <= 0 or row.get("allControlsRejected") is not True:
                    raise ValueError("inline negative controls unaudited")
            elif row.get("checks") != 13:
                raise ValueError("inline schema controls missing")
            inline.append(row)
        else:
            raise ValueError("unknown Node process kind")
    if not cli:
        raise ValueError("no actual Node CLI observations")
    counts = {"inlineControls": len(inline)}
    if group == "node":
        counts.update(rawBlockCli=len(cli), validBlocks=sum(r["valid"] for r in cli),
            rejectedInputs=sum(not r["valid"] for r in cli),
            byteIdenticalComparedBlocks=sum(r.get("independentBlockBytesCompared") is True for r in cli),
            syntheticMetricPass=sum(r.get("syntheticMetricResult") == "SYNTHETIC_PASS" for r in cli),
            syntheticMetricFail=sum(r.get("syntheticMetricResult") == "SYNTHETIC_FAIL" for r in cli),
            missingEvidenceRejections=sum(r.get("missingEvidence") is True for r in cli))
    else:
        counts.update(rawEvaluationCli=len(cli), validEvaluations=sum(r["valid"] for r in cli),
            rejectedNodeInputs=sum(not r["valid"] for r in cli),
            evaluationsWithIncompleteBundles=sum(r.get("allSubmittedBundlesRecomputed") is False for r in cli))
    if type(summary["processCounts"]) is not dict or any(type(value) is not int or value < 0 for value in summary["processCounts"].values()) or counts != summary["processCounts"]:
        raise ValueError("Node journal-derived counters differ from child summary")
    expected = ({"rawBlockCli":89, "validBlocks":23, "rejectedInputs":66,
        "byteIdenticalComparedBlocks":22, "syntheticMetricPass":18, "syntheticMetricFail":5,
        "missingEvidenceRejections":4, "inlineControls":2} if group == "node" else
        {"rawEvaluationCli":45, "validEvaluations":19, "rejectedNodeInputs":26,
        "evaluationsWithIncompleteBundles":3, "inlineControls":1})
    if counts != expected:
        raise ValueError("fixed fixture process observation coverage changed")
    negative_counts = [row["negativeControlCount"] for row in inline if "negativeControlCount" in row]
    if negative_counts != ([9] if group == "node" else [6]):
        raise ValueError("fixed inline source-pin negative control coverage changed")
    return counts


def audit_summary(raw, exit_code, group):
    result = parse(raw)
    expected_versions = {"raw": "RDINP-D7-FIXED-UNIT-CHILD-V1", "block": "RDINP-D7-FIXED-UNIT-CHILD-V1",
        "node": "RDINP-D7-NODE-LOCAL-RUN-V1", "evaluation": "RDINP-D7-RAW-BOUND-EVALUATION-LOCAL-RUN-V1"}
    if result["recordVersion"] != expected_versions[group[0]] or result["qualificationStatus"] != Q:
        raise ValueError("wrong child version/qualification")
    for key in ("testsRun", "failures", "errors", "skipped", "exitCode"):
        if type(result[key]) is not int or result[key] < 0:
            raise ValueError("strict child integer required: " + key)
    if exit_code != 0 or result["exitCode"] != exit_code or result["testsRun"] != group[4] or any(result[k] != 0 for k in ("failures", "errors", "skipped")):
        raise ValueError("suite incomplete, failed or skipped")
    if result["observationsAreScientificSamples"] is not False or result["remoteOrEndpointRun"] is not False:
        raise ValueError("child scope promotion")
    duration = result["durationSeconds"]
    if type(duration) not in (int, float) or not math.isfinite(duration) or duration < 0:
        raise ValueError("child duration invalid")
    text = result["terminalText"]
    if type(text) is not str or not re.search(r"Ran " + str(group[4]) + r" tests in [0-9.]+s", text) or not text.rstrip().endswith("OK"):
        raise ValueError("terminal unit result mismatch")
    return result, node_counts(result, group[0]) if group[0] in ("node", "evaluation") else None


def fixed_child(group_id):
    group = next(g for g in GROUPS if g[0] == group_id)
    if group[0] not in ("raw", "block"):
        raise ValueError("only the two fixed Python suites use this child")
    folder = WORKSPACE / "outputs" / group[1]
    sys.path.insert(0, str(folder))
    module = importlib.import_module(group[2])
    if Path(module.__file__).resolve() != (folder / (group[2] + ".py")).resolve():
        raise ValueError("unexpected test module origin")
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(getattr(module, group[3]))
    log = io.StringIO()
    start = time.monotonic()
    result = unittest.TextTestRunner(stream=log, verbosity=1).run(suite)
    summary = dict(recordVersion="RDINP-D7-FIXED-UNIT-CHILD-V1", qualificationStatus=Q,
        testsRun=result.testsRun, failures=len(result.failures), errors=len(result.errors), skipped=len(result.skipped),
        exitCode=0 if result.wasSuccessful() else 1, terminalText=log.getvalue(),
        durationSeconds=round(time.monotonic() - start, 6), observationsAreScientificSamples=False, remoteOrEndpointRun=False)
    print(json.dumps(summary, sort_keys=True, separators=(",", ":")))
    return summary["exitCode"]


def _run_impl(execute, mode, pins_check=check_pins):
    """Injection exists only for CONTROL_NOT_EVIDENCE tests, never public CLI."""
    real = mode == "ACTUAL_LOCAL_UNIT_PROCESSES"
    report = dict(recordVersion="RDINP-D7-LOCAL-REGRESSION-RUN-V1", qualificationStatus=Q,
        executionMode=mode, valid=False, errors=[], suites=[dict(suiteId=g[0], expectedTests=g[4], status="NOT_RUN") for g in GROUPS],
        qualified=False, approvalVerified=False, protocolDecisionFrozen=False, formalHostRunAllowed=False,
        productionMigrationComplete=False, realBoundsQualified=False, d11LatchPolicyQualified=False,
        observationsAreScientificSamples=False, historicalSuitesCombined=False, remoteOrEndpointRun=False,
        restartedWhileLive=False, retriedFailedSuites=False)
    start = time.monotonic()
    try:
        if mode not in ("ACTUAL_LOCAL_UNIT_PROCESSES", "CONTROL_NOT_EVIDENCE"):
            raise ValueError("unknown execution mode")
        manifest = source_manifest()
        pins = dict(manifest["sourcePins"])
        for name in ("run_regression_v1.py", "test_regression_v1.py", "source-manifest-v1-20261008.json"):
            path = HERE / name
            pins[path.relative_to(WORKSPACE).as_posix()] = sha(path.read_bytes())
        report["sourcePinsBefore"] = pins
        report["historicalReportPreservationOnly"] = manifest["historyReports"]
        errors = pins_check(pins)
        if errors:
            raise ValueError("preflight pins failed: " + "; ".join(errors))
        if not shutil.which("node"):
            raise ValueError("actual Node runtime unavailable; no fallback")
        report["pythonExecutable"] = sys.executable
        report["nodeExecutable"] = shutil.which("node")
        for group, entry in zip(GROUPS, report["suites"]):
            try:
                errors = pins_check(pins)
                if errors:
                    raise ValueError("pre-suite pin drift: " + "; ".join(errors))
                folder = WORKSPACE / "outputs" / group[1]
                command = [sys.executable, "-B", str(HERE / "run_regression_v1.py"), "--fixed-child", group[0]] if group[0] in ("raw", "block") else [sys.executable, "-B", str(folder / "run_local_conformance_v1.py")]
                entry.update(status="STARTED", command=command, cwd=str(folder))
                print("local unit suite started: " + group[0], file=sys.stderr, flush=True)
                process_start = time.monotonic()
                process = execute(command, cwd=str(folder), input=b"", capture_output=True, check=False)
                entry.update(exitCode=process.returncode, processDurationSeconds=round(time.monotonic() - process_start, 6),
                    stdoutSha256=sha(process.stdout), stderrSha256=sha(process.stderr),
                    stdoutBase64=base64.b64encode(process.stdout).decode("ascii"), stderrBase64=base64.b64encode(process.stderr).decode("ascii"))
                result, counts = audit_summary(process.stdout, process.returncode, group)
                entry["summary"] = result
                if counts is not None:
                    entry["recomputedTopLevelNodeCounts"] = counts
                errors = pins_check(pins)
                if errors:
                    raise ValueError("post-suite pin drift: " + "; ".join(errors))
                entry["status"] = "PASS_LOCAL_UNIT_ONLY"
            except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
                entry.update(status="FAILED_OR_UNVERIFIED", error=str(exc))
                raise ValueError("stopped at " + group[0] + ": " + str(exc)) from exc
        errors = pins_check(pins)
        report["sourcePinsAfterMatched"] = not errors
        if errors:
            raise ValueError("final pin drift: " + "; ".join(errors))
        report["valid"] = real
        report["allFixedSuiteControlsPassed"] = not real
    except (OSError, ValueError, KeyError, TypeError) as exc:
        report["errors"].append(str(exc))
    report["durationSeconds"] = round(time.monotonic() - start, 6)
    return report


def run_regression():
    return _run_impl(subprocess.run, "ACTUAL_LOCAL_UNIT_PROCESSES")


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--fixed-child" and sys.argv[2] in ("raw", "block"):
        return fixed_child(sys.argv[2])
    if len(sys.argv) != 1:
        raise SystemExit("no selectors, commands, retry or host-run options are supported")
    result = run_regression()
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
