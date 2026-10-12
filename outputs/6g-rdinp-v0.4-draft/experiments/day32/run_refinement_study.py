from __future__ import annotations

import json
import sys
import time
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent
ANALYSIS = HERE / "analysis-output"


class RecordingResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.passed = []

    def addSuccess(self, test):
        super().addSuccess(test)
        self.passed.append(test.id())


def main() -> int:
    started = time.perf_counter_ns()
    suite = unittest.defaultTestLoader.discover(str(HERE), pattern="test_refinement_contract.py")
    runner = unittest.TextTestRunner(verbosity=2, resultclass=RecordingResult)
    result = runner.run(suite)
    failures = [test.id() for test, _ in result.failures]
    errors = [test.id() for test, _ in result.errors]
    skipped = [test.id() for test, _ in result.skipped]
    summary = {
        "study": "RDINP Day32 executable refinement obligations",
        "testCount": result.testsRun,
        "passCount": len(result.passed),
        "failureCount": len(failures),
        "errorCount": len(errors),
        "skippedCount": len(skipped),
        "allPassed": result.wasSuccessful(),
        "passedTests": result.passed,
        "failedTests": failures,
        "errorTests": errors,
        "skippedTests": skipped,
        "elapsedMs": (time.perf_counter_ns() - started) / 1_000_000,
        "claimBoundary": "Executable refinement-obligation tests for the reference implementation; not a formal code refinement proof or WCET measurement."
    }
    ANALYSIS.mkdir(parents=True, exist_ok=True)
    (ANALYSIS / "study-summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
