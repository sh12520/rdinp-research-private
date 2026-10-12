from __future__ import print_function

import copy
import importlib.util
import json
import re
import unittest
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CLOCK = load_module("v3b0_clock", ROOT / "composable_clock.py")
BUILD = load_module("v3b0_build_plan", ROOT / "build_plan.py")
VERIFY = load_module("v3b0_verify_plan", ROOT / "verify_plan.py")


def read_json(relative):
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def base_material():
    return (
        read_json("fixtures/model-valid-v3b0-certificate.json"),
        read_json("fixtures/model-consumption-context.json"),
        read_json("clock-profile.json"),
    )


def apply_scenario(row):
    certificate, context, profile = base_material()
    elapsed = int(row["clientElapsedSinceIssueNs"])
    context["clientNowMonotonicNs"] = certificate["issuedClientMonotonicNs"] + elapsed
    context["serverNowMonotonicNs"] = certificate["issuedServerMonotonicNs"] + int(row["serverElapsedSinceIssueNs"])
    context["clientNowWallNs"] = certificate["issuedClientWallNs"] + elapsed
    context["serverNowWallNs"] = certificate["issuedServerWallNs"] + int(row["serverElapsedSinceIssueNs"])
    mutation = row["mutation"]
    if mutation == "CLIENT_BOOT_ID":
        context["clientBootId"] = "changed-client-boot"
    elif mutation == "SERVER_BOOT_ID":
        context["serverBootId"] = "changed-server-boot"
    elif mutation == "CHALLENGE_NONCE":
        context["challengeNonce"] = "c" * 64
    elif mutation == "STUDY_RUN_ID":
        context["studyRunId"] = "substituted-run"
    elif mutation == "TRIAL_ID":
        context["trialId"] = "substituted-trial"
    elif mutation == "PLAN_SHA256":
        context["planSha256"] = "c" * 64
    elif mutation == "EVIDENCE_SHA256":
        context["evidenceSha256"] = "d" * 64
    elif mutation == "QUALIFICATION_REPORT":
        context["approvedQualificationReportSha256"] = "6" * 64
    elif mutation == "ISSUER_BUILD":
        context["approvedIssuerBuildSha256"] = "7" * 64
    elif mutation == "VERIFIER_BUILD":
        context["approvedVerifierBuildSha256"] = "8" * 64
    elif mutation == "OFFSET_BOUND":
        certificate["offsetLowerAtIssueNs"] = -100000000
        certificate["offsetUpperAtIssueNs"] = 100000000
        at_issue, drift, certified = CLOCK.expected_derived_fields(certificate)
        certificate["certifiedAbsoluteOffsetAtIssueNs"] = at_issue
        certificate["driftAllowanceAtExpiryNs"] = drift
        certificate["certifiedAbsoluteOffsetAtExpiryNs"] = certified
    elif mutation == "DRIFT_BOUND":
        certificate["maxRelativeDriftPpb"] = 100001
        at_issue, drift, certified = CLOCK.expected_derived_fields(certificate)
        certificate["certifiedAbsoluteOffsetAtIssueNs"] = at_issue
        certificate["driftAllowanceAtExpiryNs"] = drift
        certificate["certifiedAbsoluteOffsetAtExpiryNs"] = certified
    elif mutation == "EMPTY_INTERVAL":
        certificate["offsetLowerAtIssueNs"] = 2
        certificate["offsetUpperAtIssueNs"] = 1
        at_issue, drift, certified = CLOCK.expected_derived_fields(certificate)
        certificate["certifiedAbsoluteOffsetAtIssueNs"] = at_issue
        certificate["driftAllowanceAtExpiryNs"] = drift
        certificate["certifiedAbsoluteOffsetAtExpiryNs"] = certified
    elif mutation == "ANCHOR_SPAN":
        certificate["expiresClientMonotonicNs"] += 1
    elif mutation == "WALL_CLOCK_STEP":
        certificate["wallClockStepDetected"] = True
    elif mutation == "OLD_V2_SHAPE":
        certificate = read_json("fixtures/clock-v2-rejected.json")
    elif mutation != "NONE":
        raise AssertionError("unknown mutation: %s" % mutation)
    return certificate, context, profile


class FrozenPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = read_json("v3b0-clock-plan.json")

    def test_builder_round_trip_is_exact(self):
        self.assertEqual(self.plan, BUILD.build_plan())

    def test_semantic_validator_accepts_plan(self):
        self.assertEqual([], VERIFY.validate(self.plan))

    def test_exactly_twenty_two_scenarios_and_three_repetitions(self):
        counts = Counter(item["scenario"] for item in self.plan["trials"])
        self.assertEqual(22, len(counts))
        self.assertEqual({3}, set(counts.values()))
        self.assertEqual(66, len(self.plan["trials"]))

    def test_acceptance_distribution_is_frozen(self):
        outcomes = Counter(item["expectedAcceptedForV3B"] for item in self.plan["trials"])
        self.assertEqual({True: 9, False: 57}, dict(outcomes))

    def test_formal_network_run_is_blocked(self):
        self.assertFalse(self.plan["formalNetworkRunAuthorized"])
        self.assertEqual("DESIGN_FROZEN_FORMAL_NETWORK_RUN_BLOCKED", self.plan["status"])

    def test_plan_is_bound_to_v3b_composition_plan(self):
        self.assertEqual("a98dc75a06dd20082f6ea2d9ee3a4a583974878dff52c189f936e26953c09ae2", self.plan["v3bPlanSha256"])

    def test_all_sixty_six_model_trials_match_the_oracle(self):
        for row in self.plan["trials"]:
            certificate, context, profile = apply_scenario(row)
            decision = CLOCK.evaluate_for_v3b(certificate, context, profile)
            self.assertEqual(row["expectedAcceptedForV3B"], decision["accepted"], row["trialId"])
            if row["expectedPrimaryReason"] != "ACCEPT":
                self.assertIn(row["expectedPrimaryReason"], decision["reasons"], row["trialId"])


class CertificateMathTests(unittest.TestCase):
    def test_drift_allowance_is_one_millisecond_over_ten_seconds(self):
        self.assertEqual(1000000, CLOCK.drift_allowance_ns(10000000000, 100000))

    def test_sample_interval_matches_directional_equations(self):
        sample = {"clientSendNs": 1000, "serverReceiveNs": 1060, "serverSendNs": 1070, "clientReceiveNs": 1040}
        self.assertEqual((40, 50), CLOCK.derive_sample_interval(sample, 20, 0))

    def test_non_monotonic_sample_is_rejected(self):
        sample = {"clientSendNs": 10, "serverReceiveNs": 20, "serverSendNs": 19, "clientReceiveNs": 30}
        with self.assertRaises(ValueError):
            CLOCK.derive_sample_interval(sample, 5, 0)

    def test_empty_cross_sample_intersection_is_rejected(self):
        samples = [
            {"clientSendNs": 0, "serverReceiveNs": 10, "serverSendNs": 10, "clientReceiveNs": 0},
            {"clientSendNs": 0, "serverReceiveNs": 100, "serverSendNs": 100, "clientReceiveNs": 0},
        ]
        with self.assertRaises(ValueError):
            CLOCK.derive_intersection(samples, 1, 0)

    def test_build_certificate_creates_dual_monotonic_expiry_anchors(self):
        profile = read_json("clock-profile.json")
        samples = [{
            "clientSendNs": 1000, "serverReceiveNs": 1050,
            "serverSendNs": 1051, "clientReceiveNs": 1001,
            "clientSampleMonotonicNs": 999999999000,
            "serverSampleMonotonicNs": 1999999999000,
        }]
        issuance = {
            "formalQualification": True, "certificateId": "c", "studyRunId": "r",
            "trialId": "t", "qualificationReportSha256": "4" * 64,
            "issuerBuildSha256": "5" * 64, "verifierBuildSha256": "6" * 64,
            "planSha256": "1" * 64, "challengeNonce": "2" * 64,
            "clientId": "client", "serverId": "server", "clientBootId": "cb", "serverBootId": "sb",
            "issuedClientWallNs": 1800000000000000000, "issuedServerWallNs": 1800000000000000050,
            "issuedClientMonotonicNs": 1000000000000, "issuedServerMonotonicNs": 2000000000000,
        }
        certificate = CLOCK.build_certificate(samples, issuance, profile, "3" * 64)
        self.assertEqual(profile["certificateValidityNs"], certificate["expiresClientMonotonicNs"] - certificate["issuedClientMonotonicNs"])
        self.assertEqual(profile["certificateValidityNs"], certificate["expiresServerMonotonicNs"] - certificate["issuedServerMonotonicNs"])


class ConsumptionGateTests(unittest.TestCase):
    def evaluate(self, certificate=None, context=None, profile=None):
        base_certificate, base_context, base_profile = base_material()
        return CLOCK.evaluate_for_v3b(certificate or base_certificate, context or base_context, profile or base_profile)

    def test_model_valid_fixture_is_accepted(self):
        self.assertEqual({"accepted": True, "reasons": []}, self.evaluate())

    def test_exactly_eight_seconds_remaining_is_accepted(self):
        certificate, context, profile = base_material()
        context["clientNowMonotonicNs"] = certificate["expiresClientMonotonicNs"] - 8000000000
        context["serverNowMonotonicNs"] = certificate["expiresServerMonotonicNs"] - 8000000000
        context["clientNowWallNs"] = certificate["issuedClientWallNs"] + 2000000000
        context["serverNowWallNs"] = certificate["issuedServerWallNs"] + 2000000000
        self.assertTrue(self.evaluate(certificate, context, profile)["accepted"])

    def test_one_nanosecond_less_than_eight_seconds_is_rejected(self):
        certificate, context, profile = base_material()
        context["clientNowMonotonicNs"] = certificate["expiresClientMonotonicNs"] - 7999999999
        context["clientNowWallNs"] = certificate["issuedClientWallNs"] + 2000000001
        result = self.evaluate(certificate, context, profile)
        self.assertIn("INSUFFICIENT_REMAINING_VALIDITY", result["reasons"])

    def test_expiry_is_exclusive(self):
        certificate, context, profile = base_material()
        context["clientNowMonotonicNs"] = certificate["expiresClientMonotonicNs"]
        context["clientNowWallNs"] = certificate["issuedClientWallNs"] + certificate["validForNs"]
        result = self.evaluate(certificate, context, profile)
        self.assertIn("CLIENT_CERTIFICATE_EXPIRED", result["reasons"])

    def test_client_boot_change_fails_closed(self):
        certificate, context, profile = base_material()
        context["clientBootId"] = "new-boot"
        self.assertIn("CLIENT_BOOT_ID_MISMATCH", self.evaluate(certificate, context, profile)["reasons"])

    def test_server_boot_change_fails_closed(self):
        certificate, context, profile = base_material()
        context["serverBootId"] = "new-boot"
        self.assertIn("SERVER_BOOT_ID_MISMATCH", self.evaluate(certificate, context, profile)["reasons"])

    def test_nonce_substitution_fails_closed(self):
        certificate, context, profile = base_material()
        context["challengeNonce"] = "0" * 64
        self.assertIn("CHALLENGE_NONCE_MISMATCH", self.evaluate(certificate, context, profile)["reasons"])

    def test_evidence_substitution_fails_closed(self):
        certificate, context, profile = base_material()
        context["evidenceSha256"] = "0" * 64
        self.assertIn("EVIDENCE_DIGEST_MISMATCH", self.evaluate(certificate, context, profile)["reasons"])

    def test_false_formal_qualification_fails_closed(self):
        certificate, context, profile = base_material()
        certificate["formalQualification"] = False
        self.assertIn("FORMAL_QUALIFICATION_MISSING", self.evaluate(certificate, context, profile)["reasons"])

    def test_unknown_qualification_report_fails_closed(self):
        certificate, context, profile = base_material()
        context["approvedQualificationReportSha256"] = "0" * 64
        self.assertIn("QUALIFICATION_REPORT_MISMATCH", self.evaluate(certificate, context, profile)["reasons"])

    def test_wall_clock_step_fails_closed(self):
        certificate, context, profile = base_material()
        context["clientNowWallNs"] += profile["maximumWallMonotonicDivergenceNs"] + 1
        self.assertIn("WALL_CLOCK_STEP_DETECTED", self.evaluate(certificate, context, profile)["reasons"])

    def test_old_v2_certificate_is_rejected(self):
        _, context, profile = base_material()
        result = self.evaluate(read_json("fixtures/clock-v2-rejected.json"), context, profile)
        self.assertIn("UNSUPPORTED_CERTIFICATE_VERSION", result["reasons"])

    def test_hash_binding_is_not_misrepresented_as_authentication(self):
        certificate, _, _ = base_material()
        self.assertEqual("SHA256_EVIDENCE_BINDING_NOT_AUTHENTICATION", certificate["integrityMechanism"])


class PackageStaticTests(unittest.TestCase):
    def test_json_documents_parse(self):
        for path in ROOT.rglob("*.json"):
            json.loads(path.read_text(encoding="utf-8"))

    def test_schemas_close_top_level_objects(self):
        for path in (ROOT / "schemas").glob("*.json"):
            schema = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual("object", schema["type"])
            self.assertFalse(schema["additionalProperties"])

    def test_model_fixtures_match_closed_schema_keys_and_scalar_constraints(self):
        pairs = [
            ("fixtures/model-valid-v3b0-certificate.json", "schemas/composable-clock-certificate.schema.json"),
            ("fixtures/model-consumption-context.json", "schemas/consumption-context.schema.json"),
        ]
        for fixture_name, schema_name in pairs:
            fixture = read_json(fixture_name)
            schema = read_json(schema_name)
            self.assertEqual(set(schema["required"]), set(fixture), fixture_name)
            for name, rule in schema["properties"].items():
                value = fixture[name]
                if "const" in rule:
                    self.assertEqual(rule["const"], value, "%s:%s" % (fixture_name, name))
                if "pattern" in rule:
                    self.assertIsNotNone(re.match(rule["pattern"], value), "%s:%s" % (fixture_name, name))

    def test_qualification_report_template_cannot_be_mistaken_for_a_result(self):
        template = read_json("fixtures/qualification-report-template.json")
        self.assertFalse(template["formalNetworkQualification"])
        self.assertEqual(0, template["selectedAttemptOrdinal"])
        self.assertNotEqual([], template["errors"])

    def test_no_formal_runner_is_present(self):
        runners = []
        for folder in (ROOT / "linux", ROOT / "windows"):
            runners.extend(path.name for path in folder.glob("*") if path.name.lower().startswith(("run-", "run_")))
        self.assertEqual([], runners)

    def test_required_research_artifacts_exist(self):
        required = [
            "RESEARCH-QUESTION.md", "CERTIFICATE-CONTRACT.md", "BOUND-DERIVATION.md",
            "PREREGISTRATION.md", "CLAIM-BOUNDARY.md", "FORMAL-RUN-GATE.md",
            "clock-profile.json", "v3b0-clock-plan.json",
        ]
        self.assertEqual([], [name for name in required if not (ROOT / name).is_file()])

    def test_python_sources_compile(self):
        for path in ROOT.rglob("*.py"):
            compile(path.read_text(encoding="utf-8"), str(path), "exec")


if __name__ == "__main__":
    unittest.main(verbosity=2)
