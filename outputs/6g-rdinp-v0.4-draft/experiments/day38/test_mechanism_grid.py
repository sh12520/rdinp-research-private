from __future__ import annotations

import csv
import json
import sys
import unittest
from collections import Counter
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "reference"))
from transport_mechanisms import evaluate_transport_mechanisms, select_transport_mechanism  # noqa: E402


class MechanismGridTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary = json.loads((HERE / "analysis-output" / "study-summary.json").read_text(encoding="utf-8"))
        with (HERE / "data" / "mechanism-grid.csv").open(encoding="utf-8", newline="") as handle: cls.rows = list(csv.DictReader(handle))
        with (HERE / "data" / "selection-results.csv").open(encoding="utf-8", newline="") as handle: cls.selections = list(csv.DictReader(handle))

    def test_D38_R01_grid_is_complete_and_unique(self):
        self.assertEqual(1296, len(self.selections)); self.assertEqual(5184, len(self.rows))
        self.assertEqual(1296, len({r["profileId"] for r in self.rows}))

    def test_D38_R02_every_profile_evaluates_four_modes(self):
        counts = Counter(r["profileId"] for r in self.rows)
        self.assertTrue(all(value == 4 for value in counts.values()))

    def test_D38_R03_every_profile_has_a_pareto_mode(self):
        self.assertEqual(1296, self.summary["guards"]["eachProfileHasParetoMode"])

    def test_D38_R04_selection_and_rejection_counts_are_exact(self):
        self.assertEqual(1288, self.summary["selectedProfiles"]); self.assertEqual(8, self.summary["rejectedProfiles"])

    def test_D38_R05_only_50ms_profiles_are_rejected(self):
        rejected = [row for row in self.selections if row["status"] == "REJECTED"]
        self.assertTrue(all(row["deadlineMs"] == "50" for row in rejected))

    def test_D38_R06_selected_mode_is_feasible_and_pareto(self):
        self.assertEqual(1288, self.summary["guards"]["selectedModeIsFeasibleAndPareto"])

    def test_D38_R07_zero_erasure_contracts_select_whole_message(self):
        zero = [row for row in self.selections if row["maxProofBlockErasures"] == "0"]
        self.assertEqual(432, len(zero)); self.assertTrue(all(row["selectedMode"] == "WHOLE_MESSAGE_ARQ" for row in zero))

    def test_D38_R08_fec_worst_wire_never_exceeds_whole_for_positive_e(self):
        guards = self.summary["guards"]
        self.assertEqual(guards["positiveErasureProfiles"], guards["positiveErasureFecWorstWireNoGreaterThanWhole"])

    def test_D38_R09_pareto_flags_have_no_strict_dominator(self):
        for profile_id in {r["profileId"] for r in self.rows}:
            group = [r for r in self.rows if r["profileId"] == profile_id]
            for item in group:
                dominated = any(int(other["nominalWireBytes"]) <= int(item["nominalWireBytes"]) and int(other["worstLatencyMs"]) <= int(item["worstLatencyMs"]) and (int(other["nominalWireBytes"]) < int(item["nominalWireBytes"]) or int(other["worstLatencyMs"]) < int(item["worstLatencyMs"])) for other in group)
                self.assertEqual(not dominated, item["paretoOptimal"] == "True")

    def test_D38_R10_public_result_is_reproducible(self):
        request = json.loads((HERE / "data" / "representative-request.json").read_text(encoding="utf-8"))
        expected = json.loads((HERE / "data" / "representative-result.json").read_text(encoding="utf-8"))
        self.assertEqual(expected, select_transport_mechanism(request))


if __name__ == "__main__": unittest.main()
