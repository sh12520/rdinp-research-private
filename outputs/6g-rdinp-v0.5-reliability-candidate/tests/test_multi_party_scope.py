"""Show independent pairwise resource safety is not one atomic group outcome."""

import tempfile
import unittest
from pathlib import Path

from negotiation_message import VALIDATOR
from tests.test_resource_ledger import FakeClock, commit, intent, ledger


class MultiPartyScopeTests(unittest.TestCase):
    def test_three_independent_negotiations_can_have_mixed_terminals(self):
        with tempfile.TemporaryDirectory() as directory:
            instance = ledger(Path(directory) / "resource.sqlite", FakeClock(),
                              cpu=1000, bw=2000)
            try:
                outcomes = []
                for label in ("a", "b", "c"):
                    request = intent("agent-" + label, "neg-" + label)
                    decision = instance.handle_intent(request, request["sender"]["agentId"])
                    if decision["status"] == "RESOURCE_OFFER":
                        receipt = instance.handle_commit(
                            commit(request, decision), request["sender"]["agentId"])
                        outcomes.append(receipt["status"])
                    else:
                        outcomes.append(decision["status"])
                self.assertEqual(["RESOURCE_COMMITTED", "RESOURCE_COMMITTED",
                                  "RESOURCE_REJECTED"], outcomes)
                self.assertTrue(instance.inspect_invariants()["valid"])
                self.assertEqual({"cpuMilli": 1000, "bandwidthKbps": 2000},
                                 instance.snapshot()["used"])
            finally:
                instance.close()

    def test_current_signed_message_has_no_group_identity(self):
        request = intent()
        request["groupId"] = "shared-intent-three-agents"
        self.assertTrue(list(VALIDATOR.iter_errors(request)))


if __name__ == "__main__":
    unittest.main()
