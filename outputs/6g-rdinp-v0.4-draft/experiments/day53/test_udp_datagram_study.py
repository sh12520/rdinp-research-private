import hashlib
import json
import unittest
from collections import Counter
from pathlib import Path


HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
ROWS = [json.loads(line) for line in (DATA / "udp-datagram-results.jsonl").read_text(encoding="utf-8").splitlines() if line]


class UdpDatagramStudyTests(unittest.TestCase):
    def test_D53_R01_complete_balanced_matrix(self):
        cells = Counter((row["B"], row["D"], row["R"], row["dropPhase"], row["contractCase"]) for row in ROWS)
        self.assertEqual(len(ROWS), 144)
        self.assertEqual(len(cells), 48)
        self.assertEqual(set(cells.values()), {3})
        self.assertTrue(all(row["semanticPassed"] for row in ROWS))

    def test_D53_R02_in_bound_succeeds_at_b_plus_one(self):
        rows = [row for row in ROWS if row["contractCase"] == "IN_BOUND"]
        self.assertEqual(len(rows), 72)
        self.assertTrue(all(row["success"] and row["attempts"] == row["B"] + 1 and row["failures"] == row["B"] for row in rows))

    def test_D53_R03_breach_fails_closed(self):
        rows = [row for row in ROWS if row["contractCase"] == "B_PLUS_ONE"]
        self.assertEqual(len(rows), 72)
        self.assertTrue(all(not row["success"] and row["outcome"] == "ASSUMPTION_BOUND_EXCEEDED" and row["noFalseCompletion"] for row in rows))

    def test_D53_R04_request_and_response_states_are_safe(self):
        self.assertTrue(all(row["serverBundleCount"] == 0 for row in ROWS if row["dropPhase"] == "REQUEST"))
        self.assertTrue(all(row["serverBundleCount"] == 1 for row in ROWS if row["dropPhase"] == "RESPONSE"))
        self.assertTrue(all(row["stateSafe"] for row in ROWS))

    def test_D53_R05_proxy_events_match_every_drop_plan(self):
        self.assertTrue(all(row["eventsCorrect"] for row in ROWS))
        for row in ROWS:
            event = "request_datagram_dropped" if row["dropPhase"] == "REQUEST" else "response_datagram_dropped"
            self.assertEqual(row["eventCounts"].get(event, 0), row["configuredDrops"])

    def test_D53_R06_all_payloads_are_single_datagrams(self):
        self.assertTrue(all(row["singleDatagramPayload"] for row in ROWS))
        self.assertLessEqual(max(row["maxObservedDatagramBytes"] for row in ROWS), 1400)

    def test_D53_R07_environment_limit_is_explicit(self):
        capability = json.loads((DATA / "environment-capability.json").read_text(encoding="utf-8"))
        self.assertFalse(capability["wslDistributionInstalled"])
        self.assertFalse(capability["tcNetemExecutable"])
        self.assertEqual(capability["decision"], "RUN_UDP_DATAGRAM_BRIDGE_ONLY")

    def test_D53_R08_timer_gap_blocks_deterministic_timing_claim(self):
        positive = [row for row in ROWS if row["contractCase"] == "IN_BOUND" and row["B"] > 0]
        self.assertEqual(len(positive), 48)
        self.assertTrue(all(not row["retryTimerSemanticsClosed"] for row in positive))
        self.assertEqual({row["inBoundTimerGapMs"] for row in positive}, {80, 160})

    def test_D53_R09_manifest_hashes_are_current(self):
        manifest = json.loads((HERE / "study-manifest.json").read_text(encoding="utf-8"))
        bad = [item["path"] for item in manifest["files"] if hashlib.sha256((HERE / item["path"]).read_bytes()).hexdigest() != item["sha256"]]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
