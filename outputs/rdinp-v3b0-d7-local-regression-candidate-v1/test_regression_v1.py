"""Observer/orchestrator controls, explicitly not actual suite or host evidence."""
import base64
import copy
import contextlib
import io
import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch
import run_regression_v1 as regression


class LocalRegressionV1Tests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.summaries = {}
        for group in regression.GROUPS:
            if group[0] in ("raw", "block"):
                self.summaries[group[0]] = dict(recordVersion="RDINP-D7-FIXED-UNIT-CHILD-V1",
                    qualificationStatus=regression.Q, testsRun=group[4], failures=0, errors=0, skipped=0,
                    exitCode=0, terminalText="Ran " + str(group[4]) + " tests in 0.001s\nOK\n",
                    durationSeconds=0.001, observationsAreScientificSamples=False, remoteOrEndpointRun=False)
            else:
                name = "local-run-v1-20261007.json" if group[0] == "node" else "local-run-v2-20261007.json"
                self.summaries[group[0]] = regression.parse((regression.WORKSPACE / "outputs" / group[1] / name).read_bytes())

    def execute_control(self, args, **kw):
        group_id = regression.GROUPS[len(self.calls)][0]
        self.calls.append((args, kw))
        return subprocess.CompletedProcess(args, 0, json.dumps(self.summaries[group_id]).encode(), b"")

    def run_control(self, execute=None, pins_check=regression.check_pins):
        with contextlib.redirect_stderr(io.StringIO()):
            result = regression._run_impl(self.execute_control if execute is None else execute,
                "CONTROL_NOT_EVIDENCE", pins_check=pins_check)
        self.assertIs(result["valid"], False)
        self.assertEqual("CONTROL_NOT_EVIDENCE", result["executionMode"])
        for field in ("qualified", "approvalVerified", "formalHostRunAllowed", "protocolDecisionFrozen",
                      "productionMigrationComplete", "realBoundsQualified", "d11LatchPolicyQualified"):
            self.assertIs(result[field], False)
        return result

    def test_control_success_cannot_publish_actual_or_scientific_evidence(self):
        result = self.run_control()
        self.assertEqual([], result["errors"])
        self.assertIs(result["allFixedSuiteControlsPassed"], True)
        self.assertEqual(4, len(self.calls))
        self.assertEqual([11,13,17,21], [s["summary"]["testsRun"] for s in result["suites"]])
        self.assertNotIn("totalTests", result)
        for entry in result["suites"]:
            raw = base64.b64decode(entry["stdoutBase64"], validate=True)
            self.assertEqual(entry["stdoutSha256"], regression.sha(raw))
            self.assertEqual(entry["summary"], regression.parse(raw))
        for args, kw in self.calls:
            self.assertEqual(regression.sys.executable, args[0])
            self.assertEqual("-B", args[1])
            self.assertIs(kw["check"], False)
            self.assertEqual(b"", kw["input"])
            self.assertIs(kw["capture_output"], True)

    def test_manifest_drift_fails_before_any_process(self):
        original = Path.read_bytes
        def read(path):
            raw = original(path)
            return raw+b" " if path == regression.MANIFEST else raw
        with patch.object(Path, "read_bytes", read):
            result = self.run_control()
        self.assertIn("manifest byte pin drift", result["errors"][0])
        self.assertEqual([], self.calls)

    def test_preflight_source_drift_fails_before_any_process(self):
        result = self.run_control(pins_check=lambda pins:["modified source"])
        self.assertIn("preflight pins failed", result["errors"][0])
        self.assertEqual([], self.calls)
        self.assertTrue(all(s["status"] == "NOT_RUN" for s in result["suites"]))

    def test_post_suite_drift_preserves_raw_result_and_stops_without_retry(self):
        count = 0
        def pins_check(pins):
            nonlocal count
            count += 1
            return ["modified during suite"] if count == 3 else []
        result = self.run_control(pins_check=pins_check)
        self.assertEqual(1, len(self.calls))
        self.assertIn("post-suite pin drift", result["errors"][0])
        self.assertIn("stdoutBase64", result["suites"][0])
        self.assertTrue(all(s["status"] == "NOT_RUN" for s in result["suites"][1:]))

    def test_missing_node_has_no_fallback(self):
        with patch.object(regression.shutil, "which", return_value=None):
            result = self.run_control()
        self.assertEqual([], self.calls)
        self.assertIn("Node runtime unavailable", result["errors"][0])

    def test_nonzero_actual_return_preserved_even_if_summary_claims_ok(self):
        def failed(args, **kw):
            process = self.execute_control(args, **kw)
            return subprocess.CompletedProcess(args, 2, process.stdout, b"actual process failed")
        result = self.run_control(failed)
        self.assertEqual(1, len(self.calls))
        self.assertEqual(2, result["suites"][0]["exitCode"])
        self.assertEqual(b"actual process failed", base64.b64decode(result["suites"][0]["stderrBase64"]))
        self.assertIn("suite incomplete", result["errors"][0])

    def test_errors_skips_count_bool_and_scope_promotion_fail(self):
        original = copy.deepcopy(self.summaries["raw"])
        for key, value in (("failures",1),("errors",1),("skipped",1),("testsRun",10),
            ("testsRun",True),("exitCode",False),("durationSeconds",-1),
            ("qualificationStatus","QUALIFIED"),("remoteOrEndpointRun",True),
            ("observationsAreScientificSamples",True),("terminalText","OK")):
            with self.subTest(key=key,value=value):
                self.calls=[];self.summaries["raw"]=copy.deepcopy(original)
                self.summaries["raw"][key]=value
                result=self.run_control()
                self.assertEqual(1,len(self.calls))
                self.assertTrue(result["errors"])

    def test_corrupt_duplicate_key_nonfinite_utf8_child_output_preserved(self):
        for raw in (b"{}",b'{"a":1,"a":2}',b'{"x":NaN}',b"\xff",b"noise\n{}",b"[]"):
            with self.subTest(raw=raw):
                self.calls=[]
                def bad(args, **kw):
                    self.calls.append((args,kw));return subprocess.CompletedProcess(args,0,raw,b"")
                result=self.run_control(bad)
                self.assertEqual(raw,base64.b64decode(result["suites"][0]["stdoutBase64"]))
                self.assertTrue(result["errors"])
                self.assertEqual(1,len(self.calls))

    def test_spawn_failure_does_not_fabricate_exit_or_restart(self):
        count=0
        def failed(args,**kw):
            nonlocal count
            count+=1;raise OSError("process not spawned")
        result=self.run_control(failed)
        self.assertEqual(1,count)
        self.assertNotIn("exitCode",result["suites"][0])
        self.assertNotIn("stdoutBase64",result["suites"][0])
        self.assertIn("process not spawned",result["errors"][0])

    def test_node_counter_and_journal_drift_rejected(self):
        group=regression.GROUPS[2]
        baseline=self.summaries["node"]
        for change in (lambda s:s["processCounts"].update(rawBlockCli=0),
            lambda s:s["actualSubprocessRecords"][0].update(kind="unknown"),
            lambda s:s["actualSubprocessRecords"][0].update(ordinal=2),
            lambda s:s["actualSubprocessRecords"][0].update(stdoutSha256="bad"),
            lambda s:s["actualSubprocessRecords"][0].update(exitCode=0),
            lambda s:s.update(nodeProcesses=0),
            lambda s:s["processCounts"].update(inlineControls=True)):
            summary=copy.deepcopy(baseline);change(summary)
            with self.assertRaises(ValueError):regression.audit_summary(json.dumps(summary).encode(),0,group)

    def test_evaluation_missing_evidence_and_positive_then_corrupted_controls_not_relabelled(self):
        result=self.run_control()
        entry=result["suites"][3]
        self.assertEqual({"rawEvaluationCli":45,"validEvaluations":19,"rejectedNodeInputs":26,
            "evaluationsWithIncompleteBundles":3,"inlineControls":1},entry["recomputedTopLevelNodeCounts"])
        self.assertIs(entry["summary"]["observationsAreScientificSamples"],False)

    def test_fixed_fixture_coverage_guard_detects_consistent_undercount(self):
        summary=copy.deepcopy(self.summaries["evaluation"])
        rows=summary["actualSubprocessRecords"]
        first_cli=next(index for index,row in enumerate(rows) if row["kind"]=="raw-evaluation-cli")
        removed=rows.pop(first_cli)
        for index,row in enumerate(rows,1):row["ordinal"]=index
        summary["nodeProcesses"]-=1
        summary["processCounts"]["rawEvaluationCli"]-=1
        summary["processCounts"]["validEvaluations" if removed["valid"] else "rejectedNodeInputs"]-=1
        if removed.get("allSubmittedBundlesRecomputed") is False:
            summary["processCounts"]["evaluationsWithIncompleteBundles"]-=1
        with self.assertRaisesRegex(ValueError,"fixture process observation coverage"):
            regression.audit_summary(json.dumps(summary).encode(),0,regression.GROUPS[3])

    def test_workspace_escape_paths_and_bad_digest_drift_rejected(self):
        for path in ("../../outside", "C:/outside", "/outside", "outputs\\file"):
            with self.assertRaises(ValueError):regression.source_path(path)
        self.assertTrue(regression.check_pins({"outputs/rdinp-final-goal-v1-20260924.md":"0"*64}))

    def test_public_entrypoint_has_no_injection_or_selector(self):
        sentinel=object()
        with patch.object(regression,"_run_impl",return_value=sentinel) as run:
            self.assertIs(regression.run_regression(),sentinel)
            run.assert_called_once_with(regression.subprocess.run,"ACTUAL_LOCAL_UNIT_PROCESSES")
        with patch.object(regression.sys,"argv",["run_regression_v1.py","--skip-evaluation"]):
            with self.assertRaises(SystemExit):regression.main()


if __name__ == "__main__":
    unittest.main()
