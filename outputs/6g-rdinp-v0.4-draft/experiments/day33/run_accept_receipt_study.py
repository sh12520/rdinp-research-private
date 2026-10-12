from __future__ import annotations

import json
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
    suite = unittest.defaultTestLoader.discover(str(HERE), pattern="test_accept_receipt.py")
    result = unittest.TextTestRunner(verbosity=2, resultclass=RecordingResult).run(suite)
    failures = [test.id() for test, _ in result.failures]
    errors = [test.id() for test, _ in result.errors]
    vector = json.loads((HERE / "vectors" / "accept-receipt-vector.json").read_text(encoding="utf-8"))
    receipt = vector["receipt"]
    unsigned = dict(receipt)
    unsigned.pop("signature", None)
    compact = lambda value: len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    summary = {
        "study": "RDINP Day33 signed ACCEPT_RECEIPT",
        "algorithm": "ES256",
        "canonicalization": "JCS-RFC8785",
        "format": "JWS-COMPACT-DETACHED",
        "scope": "RDINP-REPLICA-ACCEPT-V0.4-DRAFT",
        "testCount": result.testsRun,
        "passCount": len(result.passed),
        "failureCount": len(failures),
        "errorCount": len(errors),
        "allPassed": result.wasSuccessful(),
        "offlineSignerAvailabilityTestPassed": any("R04" in name for name in result.passed),
        "publicVectorReceiptWireBytes": compact(receipt),
        "publicVectorUnsignedJsonBytes": compact(unsigned),
        "publicVectorJwsArtifactBytes": len(receipt["signature"]["value"].encode("ascii")),
        "publicVectorTwoReceiptArrayBytes": compact([receipt, receipt]),
        "passedTests": result.passed,
        "failedTests": failures,
        "errorTests": errors,
        "elapsedMs": (time.perf_counter_ns() - started) / 1_000_000,
        "claimBoundary": "Real ES256 signed-receipt functional security tests on localhost; not a Byzantine-quorum proof, revocation proof, or WCET measurement."
    }
    ANALYSIS.mkdir(parents=True, exist_ok=True)
    (ANALYSIS / "study-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
