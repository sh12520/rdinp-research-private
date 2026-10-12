import hashlib
import importlib.util
import json
import unittest
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


BUILD = load_module("v3b_build_plan", ROOT / "build_plan.py")
VERIFY = load_module("v3b_verify_plan", ROOT / "verify_plan.py")


class FrozenPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = json.loads((ROOT / "v3b-plan.json").read_text(encoding="utf-8"))

    def test_builder_round_trip_is_exact(self):
        self.assertEqual(self.plan, BUILD.build_plan())

    def test_semantic_validator_accepts_frozen_plan(self):
        self.assertEqual([], VERIFY.validate(self.plan))

    def test_exactly_twelve_scenarios_three_repetitions(self):
        counts = Counter(row["scenario"] for row in self.plan["trials"])
        self.assertEqual(12, len(counts))
        self.assertEqual({3}, set(counts.values()))
        self.assertEqual(36, len(self.plan["trials"]))

    def test_terminal_and_release_distributions_are_frozen(self):
        terminals = Counter(row["expectedTerminal"] for row in self.plan["trials"])
        releases = Counter(row["expectedResourceByReleaseDeadline"] for row in self.plan["trials"])
        self.assertEqual({
            "ASSUMPTION_BOUND_EXCEEDED": 9,
            "CLOCK_BOUND_REJECTED": 6,
            "RESOURCE_COMMITTED": 15,
            "RESOURCE_REJECTED": 6,
        }, dict(terminals))
        self.assertEqual({"AVAILABLE": 9, "CONFIRMED": 15, "EXPIRED": 6, "REJECTED": 6}, dict(releases))

    def test_round_trip_budget_is_nine(self):
        self.assertEqual(2, self.plan["burstBound"])
        self.assertEqual("(B+1)^2", self.plan["attemptBudgetDerivation"])
        self.assertEqual(9, self.plan["maxAttemptsPerRoundTrip"])
        self.assertTrue(all(row["maxAttemptsPerRoundTrip"] == 9 for row in self.plan["trials"]))

    def test_worst_legal_trace_requires_attempt_nine(self):
        rows = [row for row in self.plan["trials"] if row["scenario"] == "VALID_TWO_PHASE_COMPOSED_WORST"]
        self.assertEqual(3, len(rows))
        for row in rows:
            for phase in (row["intentPhase"], row["commitPhase"]):
                self.assertEqual(9, phase["attempts"])
                self.assertEqual([1, 2, 4, 5, 7, 8], phase["requestDropAttempts"])
                self.assertEqual([3, 6], phase["responseDropAttempts"])
                self.assertTrue(phase["completed"])

    def test_out_of_bound_trials_do_not_claim_agreement(self):
        rows = [row for row in self.plan["trials"] if row["expectedTerminal"] == "ASSUMPTION_BOUND_EXCEEDED"]
        self.assertEqual(9, len(rows))
        self.assertTrue(all(row["agreementRequired"] is False for row in rows))

    def test_invalid_clock_rejects_before_resource_effect(self):
        rows = [row for row in self.plan["trials"] if row["clockCase"] in ("EXPIRED", "OFFSET_EXCEEDED")]
        self.assertEqual(6, len(rows))
        for row in rows:
            self.assertEqual("CLOCK_BOUND_REJECTED", row["expectedTerminal"])
            self.assertEqual("AVAILABLE", row["expectedResourceAtTerminal"])

    def test_wire_accounting_is_exact(self):
        for row in self.plan["trials"]:
            wire = row["expectedLogicalWire"]
            self.assertEqual(wire["clientRequests"], wire["requestsForwarded"] + wire["controlledRequestDrops"])
            self.assertEqual(wire["serverResponses"], wire["responsesDelivered"] + wire["controlledResponseDrops"])

    def test_formal_run_is_blocked(self):
        self.assertFalse(self.plan["formalRunAuthorized"])
        self.assertEqual("DESIGN_FROZEN_FORMAL_RUN_BLOCKED", self.plan["status"])


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.contract = json.loads((ROOT / "assumption-contract.json").read_text(encoding="utf-8"))

    def test_deadline_algebra_has_fixed_reserve(self):
        deadline = self.contract["deadline"]
        derived = (
            deadline["criticalRoundTrips"] * deadline["attemptBudgetPerRoundTrip"] * deadline["attemptTimeoutMs"]
            + deadline["processingGuardMs"]
            + deadline["schedulingGuardMs"]
            + deadline["clockTranslationGuardMs"]
            + deadline["terminalizationGuardMs"]
        )
        self.assertEqual(5500, derived)
        self.assertEqual(6000, deadline["fixedDeadlineMs"])
        self.assertEqual(500, deadline["fixedDeadlineMs"] - derived)

    def test_certificate_lifetime_covers_trial(self):
        remaining_ms = self.contract["clock"]["minimumRemainingValidityNsAtTrialStart"] // 1000000
        self.assertGreaterEqual(remaining_ms, self.contract["deadline"]["fixedDeadlineMs"] + 2000)

    def test_semantic_identity_excludes_attempt(self):
        identity = self.contract["identity"]
        self.assertIn("attempt", identity["semanticDigestExcludes"])
        self.assertIn("attempt", identity["transportIdentity"])
        self.assertNotIn("attempt", identity["semanticDigestIncludes"])

    def test_server_clock_is_authoritative_for_lease(self):
        self.assertEqual("SERVER_LOCAL_MONOTONIC", self.contract["resource"]["authoritativeClock"])


class PackageStaticTests(unittest.TestCase):
    def test_json_files_parse_and_schemas_close_top_level_objects(self):
        for path in ROOT.rglob("*.json"):
            document = json.loads(path.read_text(encoding="utf-8"))
            if "schemas" in path.parts:
                self.assertEqual("object", document["type"], str(path))
                self.assertFalse(document["additionalProperties"], str(path))

    def test_old_clock_fixture_is_explicitly_rejected(self):
        fixture = json.loads((ROOT / "fixtures" / "clock-v2-rejection-fixture.json").read_text(encoding="utf-8"))
        self.assertFalse(fixture["formalQualification"])
        self.assertIn("CERTIFICATE_EXPIRED", fixture["expectedV3BRejectionReasons"])
        self.assertIn("MONOTONIC_BOOT_BINDINGS_MISSING", fixture["expectedV3BRejectionReasons"])

    def test_no_formal_runner_is_present(self):
        prohibited = []
        for folder in (ROOT / "linux", ROOT / "windows"):
            for path in folder.glob("*"):
                if path.name.lower().startswith("run-") or path.name.lower().startswith("run_"):
                    prohibited.append(path.name)
        self.assertEqual([], prohibited)

    def test_required_research_artifacts_exist(self):
        required = [
            "RESEARCH-QUESTION.md",
            "SYSTEM-MODEL.md",
            "STATE-MACHINE.md",
            "DEADLINE-DERIVATION.md",
            "PREREGISTRATION.md",
            "CLAIM-BOUNDARY.md",
            "FORMAL-RUN-GATE.md",
            "assumption-contract.json",
            "v3b-plan.json",
        ]
        self.assertEqual([], [name for name in required if not (ROOT / name).is_file()])

    def test_provenance_hashes_are_well_formed_and_claims_are_separate(self):
        provenance = json.loads((ROOT / "provenance.json").read_text(encoding="utf-8"))
        self.assertIn("must not be statistically pooled", provenance["rule"])
        for item in provenance["inputs"]:
            self.assertEqual(64, len(item["sha256"]))
            int(item["sha256"], 16)

    def test_python_sources_compile_without_writing_bytecode(self):
        for path in ROOT.rglob("*.py"):
            compile(path.read_text(encoding="utf-8"), str(path), "exec")


if __name__ == "__main__":
    unittest.main(verbosity=2)

