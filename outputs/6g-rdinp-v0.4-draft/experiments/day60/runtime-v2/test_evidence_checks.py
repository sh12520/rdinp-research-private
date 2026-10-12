"""Read-only regressions against retained run3, no new sockets or trials."""
import ast
import copy
import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from loopback_matrix import check
from timing import contract

ROOT = Path(__file__).resolve().parent


class EvidenceChecks(unittest.TestCase):
    def test_sources_parse_with_python36_grammar(self):
        for name in ("timing.py", "ledger.py", "udp_runtime.py", "loopback_matrix.py",
                     "test_ledger.py", "verify_package.py"):
            ast.parse((ROOT / name).read_text(encoding="utf-8"), filename=name, feature_version=(3, 6))

    def test_candidate_matches_runtime_for_all_rows(self):
        plans = json.loads((ROOT / "candidate-plan.json").read_text())["rows"]
        self.assertEqual(72, len(plans))
        self.assertEqual(648, sum(p["expectedPcapPacketCount"] for p in plans))
        for row in plans:
            self.assertEqual(contract(row["B"]), row["timingV2"])

    def load(self, plan):
        directory = ROOT / "local-evidence-20260919-run3" / plan["trialId"]
        read = lambda name: json.loads((directory / name).read_text())
        old = read("validation.json")
        relay = SimpleNamespace(events=read("relay.json"), error=("unknown recorded relay error" if "relay-error" in old["errors"] else None))
        return read("client.json"), read("server.json"), relay

    def test_reporting_changes_preserve_retained_failure(self):
        plans = json.loads((ROOT / "candidate-plan.json").read_text())["rows"]
        results = [check(p, *self.load(p)) for p in plans]
        self.assertEqual(71, sum(int(r["valid"]) for r in results))
        self.assertEqual(["D60-COMP-B1-AFTER_RESERVE-RESPONSE-IN_BOUND-R2"],
                         [r["trialId"] for r in results if not r["valid"]])

    def test_checks_reject_forged_commit_and_orphan(self):
        plan = json.loads((ROOT / "candidate-plan.json").read_text())["rows"][0]
        client, server, relay = self.load(plan)
        server = copy.deepcopy(server)
        server["snapshot"]["committed"] = {"cpuMilli": 3000, "bandwidthKbps": 12000}
        server["snapshot"]["tentative"] = {"cpuMilli": 3000, "bandwidthKbps": 12000}
        result = check(plan, client, server, relay)
        self.assertIn("committed-vector", result["errors"])
        self.assertIn("orphan-reservation", result["errors"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
