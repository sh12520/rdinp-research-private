import csv
import json
import sys
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "reference"))
from replicated_resource_timing import admit, calculate_bounds  # noqa: E402


class ReplicatedResourceTimingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (HERE / "data" / "timing-grid.csv").open(encoding="utf-8", newline="") as handle:
            cls.rows = list(csv.DictReader(handle))
        cls.definition = json.loads((HERE / "data" / "grid-definition.json").read_text(encoding="utf-8"))

    def scenario(self, name):
        return [r for r in self.rows if r["scenario"] == name]

    def test_D46_R01_complete_unique_grid(self):
        self.assertEqual(len(self.rows), 5760)
        self.assertEqual(len({(r["profileId"], r["sourceProfileId"], r["scenario"]) for r in self.rows}), 5760)

    def test_D46_R02_formula_recomputed_for_every_contract(self):
        seen = set()
        for row in self.rows:
            if row["profileId"] in seen:
                continue
            seen.add(row["profileId"])
            profile = {
                key: int(row[key]) for key in (
                    "boundedConsecutiveLosses", "retryIntervalMs", "maxOneWayDelayMs",
                    "fragmentPayloadBytes", "clockErrorMs", "restartBoundMs", "proofWireBytes",
                )
            }
            profile.update({"maxProcessingMs": 2, "maxSecurityProcessingMs": 2,
                            "certifiedEncodeMs": 2, "maxReassemblyMs": 3,
                            "certifiedVerifyMs": 2, "certifiedPersistMs": 3,
                            "proofFragments": int(row["proofFragments"])})
            calculated = calculate_bounds(profile)
            self.assertEqual(calculated.certified_deadline_ms, int(row["certifiedDeadlineBoundMs"]))

    def test_D46_R03_deadline_equality_is_inclusive(self):
        rows = self.scenario("S06_DEADLINE_EQUALITY")
        self.assertTrue(all(r["outcome"] == "COMMIT" and r["terminalTimeMs"] == r["deadlineMs"] for r in rows))

    def test_D46_R04_deadline_minus_one_rejects_before_prepare(self):
        rows = self.scenario("S07_DEADLINE_MINUS_ONE")
        self.assertTrue(all(r["outcome"] == "REJECTED_TIME_BUDGET" and r["prepareSent"] == "0" for r in rows))

    def test_D46_R05_no_quorum_rejects_before_prepare(self):
        rows = self.scenario("S05_NO_QUORUM_PRE_ADMISSION")
        self.assertTrue(all(r["outcome"] == "REJECTED_NO_QUORUM" for r in rows))
        self.assertTrue(all(r["prepareSent"] == "0" and r["radioState"] == r["bufferState"] == "NONE" for r in rows))

    def test_D46_R06_b_plus_one_is_breach_not_false_completion(self):
        rows = self.scenario("S09_PROOF_LOSS_B_PLUS_ONE")
        self.assertTrue(all(r["outcome"] == "ASSUMPTION_BOUND_EXCEEDED" for r in rows))
        self.assertTrue(all(r["guaranteeApplicable"] == "0" and r["noFalseCompletion"] == "1" for r in rows))
        self.assertTrue(all(r["radioState"] == r["bufferState"] == "PREPARED" and r["terminalAtomic"] == "0" for r in rows))

    def test_D46_R07_fragment_mismatch_fails_closed(self):
        rows = self.scenario("S10_PROOF_FRAGMENT_MISMATCH")
        self.assertTrue(all(r["outcome"] == "PROOF_FRAGMENT_COUNT_MISMATCH" for r in rows))
        self.assertTrue(all(r["prepareSent"] == "0" and r["radioState"] == "NONE" for r in rows))

    def test_D46_R08_all_expected_oracles_pass(self):
        self.assertTrue(all(r["passed"] == "1" and r["terminatedByDeadline"] == "1" for r in self.rows))

    def test_D46_R09_bound_is_monotone_in_loss_budget(self):
        groups = {}
        for r in self.scenario("S01_CERTIFIED_NORMAL"):
            key = (r["sourceProfileId"], r["retryIntervalMs"], r["maxOneWayDelayMs"],
                   r["fragmentPayloadBytes"], r["clockErrorMs"], r["restartBoundMs"])
            groups.setdefault(key, []).append((int(r["boundedConsecutiveLosses"]), int(r["certifiedDeadlineBoundMs"])))
        self.assertTrue(all([b for _, b in sorted(values)] == sorted(b for _, b in values) for values in groups.values()))

    def test_D46_R10_claim_boundary_excludes_wall_clock(self):
        self.assertIn("no wall-clock", self.definition["claimBoundary"])
        self.assertTrue(all("wall" not in key.lower() for key in self.rows[0]))


if __name__ == "__main__":
    unittest.main()
