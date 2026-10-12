import csv
import hashlib
import json
import unittest
from pathlib import Path

from timer_semantics import AbsoluteRetryContract, execute


HERE = Path(__file__).resolve().parent
DATA = HERE / "data"


class TimerDecisionTests(unittest.TestCase):
    def test_D54_R01_selected_option_is_unique(self):
        with (DATA / "option-comparison.csv").open(encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        selected = [row for row in rows if row["decision"] == "SELECTED"]
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0]["option"], "ABSOLUTE_RETRY_SCHEDULE")
        self.assertEqual(int(selected[0]["totalScore"]), 28)

    def test_D54_R02_all_twelve_boundary_vectors_pass(self):
        vectors = json.loads((DATA / "boundary-vectors.json").read_text(encoding="utf-8"))
        self.assertEqual(len(vectors), 12)
        self.assertEqual({item["B"] for item in vectors}, {0, 1, 2})
        self.assertTrue(all(item["passed"] for item in vectors))

    def test_D54_R03_closed_guard_accepts_equality(self):
        contract = AbsoluteRetryContract(2, 4, 12)
        result = execute(contract, contract.terminal_guard_ms, contract.terminal_guard_ms)
        self.assertEqual(result["outcome"], "RESPONSE_ACCEPTED")

    def test_D54_R04_deadline_minus_one_rejects_before_send(self):
        contract = AbsoluteRetryContract(1, 8, 20)
        result = execute(contract, contract.terminal_guard_ms - 1, contract.terminal_guard_ms)
        self.assertEqual(result["outcome"], "REJECTED_TIME_BUDGET")
        self.assertEqual(result["attemptsSent"], 0)

    def test_D54_R05_response_after_guard_fails_closed(self):
        contract = AbsoluteRetryContract(1, 8, 20)
        result = execute(contract, contract.terminal_guard_ms, contract.terminal_guard_ms + 1)
        self.assertEqual(result["outcome"], "ASSUMPTION_BOUND_EXCEEDED")
        self.assertEqual(result["attemptsSent"], 2)

    def test_D54_R06_response_retry_tie_suppresses_extra_send(self):
        contract = AbsoluteRetryContract(2, 4, 12)
        result = execute(contract, contract.terminal_guard_ms, 4)
        self.assertEqual(result["outcome"], "RESPONSE_ACCEPTED")
        self.assertEqual(result["attemptsSent"], 1)

    def test_D54_R07_day53_gap_has_constructive_witnesses(self):
        items = json.loads((DATA / "minimal-counterexamples.json").read_text(encoding="utf-8"))
        gaps = [item for item in items if item["counterexampleId"].startswith("CE01")]
        self.assertEqual([item["missingMs"] for item in gaps], [80, 160])

    def test_D54_R08_candidate_contract_fields_are_derived_exactly(self):
        for b in (0, 1, 2):
            candidate = AbsoluteRetryContract(b, 4, 12).as_candidate()
            self.assertEqual(candidate["maxAttempts"], b + 1)
            self.assertEqual(candidate["terminalGuardOffsetMs"], b * 4 + 12)
            self.assertEqual(candidate["sameTimestampPrecedence"], "VALID_RESPONSE_BEFORE_RETRY_BEFORE_GUARD")

    def test_D54_R09_manifest_hashes_are_current(self):
        manifest = json.loads((HERE / "study-manifest.json").read_text(encoding="utf-8"))
        bad = [item["path"] for item in manifest["files"] if hashlib.sha256((HERE / item["path"]).read_bytes()).hexdigest() != item["sha256"]]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
