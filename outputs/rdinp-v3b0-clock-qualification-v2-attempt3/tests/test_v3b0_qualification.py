from __future__ import print_function

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "common"))


def load_module(name, relative):
    spec = importlib.util.spec_from_file_location(name, str(ROOT / relative))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PLAN = load_module("v3b0q_plan", "common/plan.py")
CLOCK = load_module("v3b0q_clock", "common/clock_math.py")
PCAP = load_module("v3b0q_pcap", "common/pcap_evidence.py")
MODEL = load_module("v3b0q_model", "common/lifecycle_model.py")
LEDGER = load_module("v3b0q_ledger", "common/hash_ledger.py")
REPORT = load_module("v3b0q_report", "common/qualification_report.py")


def read_json(relative):
    return json.loads((ROOT / relative).read_text(encoding="utf-8-sig"))


class FrozenPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = read_json("qualification-plan.json")

    def test_plan_builder_round_trip(self):
        self.assertEqual(self.plan, PLAN.build_frozen_plan(ROOT))
        self.assertEqual([], PLAN.validate_plan(self.plan, ROOT))

    def test_three_certificates_seventy_five_samples_twelve_observations(self):
        self.assertEqual(3, self.plan["trialCount"])
        self.assertEqual(75, sum(item["sampleTarget"] for item in self.plan["trials"]))
        self.assertEqual(12, self.plan["liveObservationCount"])

    def test_exact_aggregate_probe_shape(self):
        self.assertEqual(85, sum(item["expectedClientProbeSends"] for item in self.plan["trials"]))
        self.assertEqual(6, sum(item["expectedRequestDrops"] for item in self.plan["trials"]))
        self.assertEqual(79, sum(item["expectedServerProbeResponses"] for item in self.plan["trials"]))
        self.assertEqual(4, sum(item["expectedResponseDrops"] for item in self.plan["trials"]))
        self.assertEqual(75, sum(item["expectedClientProbeResponses"] for item in self.plan["trials"]))

    def test_profile_and_retry_budget_are_frozen(self):
        self.assertEqual(2, self.plan["burstBound"])
        self.assertEqual(9, self.plan["maxAttemptsPerRoundTrip"])
        self.assertEqual(10000000000, self.plan["profile"]["certificateValidityNs"])
        self.assertEqual(8000000000,
                         self.plan["profile"]["minimumRemainingValidityNsAtV3BStart"])
        self.assertEqual(1000000, CLOCK.ceil_drift_ns(10000000000, 100000))


class CandidateCertificateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = read_json("qualification-plan.json")

    def material(self):
        base_wall = 1800000000000000000
        sample = {
            "sequence": 1, "attempt": 1,
            "clientSendWallNs": str(base_wall),
            "serverReceiveWallNs": str(base_wall + 51000000),
            "serverSendWallNs": str(base_wall + 51050000),
            "clientReceiveWallNs": str(base_wall + 2000000),
            "clientSendMonotonicNs": "1000000000000",
            "serverReceiveMonotonicNs": "2000000001000",
            "serverSendMonotonicNs": "2000000051000",
            "clientReceiveMonotonicNs": "1000002000000",
            "requestPayloadSha256": "1" * 64,
            "responsePayloadSha256": "2" * 64,
        }
        issuance = {
            "certificateId": "certificate-1", "studyRunId": "run-1",
            "trialId": "trial-1", "challengeRequestId": "request-1",
            "challengeNonce": "3" * 64,
            "clientId": "client", "serverId": "server",
            "clientBootId": "client-boot", "serverBootId": "server-boot",
            "issuedClientWallNs": base_wall + 3000000,
            "issuedServerWallNs": base_wall + 52000000,
            "issuedClientMonotonicNs": 1000003000000,
            "issuedServerMonotonicNs": 2000001000000,
        }
        samples = []
        for sequence in range(1, 26):
            current = dict(sample)
            current["sequence"] = sequence
            samples.append(current)
        return samples, issuance

    def context(self, certificate, age_ns):
        return {
            "studyRunId": certificate["studyRunId"],
            "trialId": certificate["trialId"],
            "planSha256": certificate["planSha256"],
            "qualificationPlanSha256": certificate["qualificationPlanSha256"],
            "challengeNonce": certificate["challengeNonce"],
            "clientId": certificate["clientId"],
            "serverId": certificate["serverId"],
            "clientBootId": certificate["clientBootId"],
            "serverBootId": certificate["serverBootId"],
            "issuerBuildSha256": certificate["issuerBuildSha256"],
            "verifierBuildSha256": certificate["verifierBuildSha256"],
            "evidenceSha256": certificate["evidenceSha256"],
            "clientNowMonotonicNs": certificate["issuedClientMonotonicNs"] + age_ns,
            "serverNowMonotonicNs": certificate["issuedServerMonotonicNs"] + age_ns,
            "clientNowWallNs": certificate["issuedClientWallNs"] + age_ns,
            "serverNowWallNs": certificate["issuedServerWallNs"] + age_ns,
        }

    def test_qualification_run_can_emit_only_candidate(self):
        samples, issuance = self.material()
        certificate = CLOCK.build_certificate(samples, issuance, self.plan, "4" * 64)
        self.assertFalse(certificate["formalQualification"])
        self.assertTrue(certificate["qualificationCandidate"])
        self.assertEqual(CLOCK.ZERO_HASH, certificate["qualificationReportSha256"])

    def test_formal_mode_requires_nonzero_report(self):
        samples, issuance = self.material()
        with self.assertRaises(ValueError):
            CLOCK.build_certificate(samples, issuance, self.plan, "4" * 64,
                                    formal_qualification=True)
        certificate = CLOCK.build_certificate(
            samples, issuance, self.plan, "4" * 64,
            formal_qualification=True, qualification_report_sha256="5" * 64)
        self.assertTrue(certificate["formalQualification"])
        self.assertFalse(certificate["qualificationCandidate"])

    def test_issue_mid_pre_and_post_lifecycle(self):
        samples, issuance = self.material()
        certificate = CLOCK.build_certificate(samples, issuance, self.plan, "4" * 64)
        expected = ((0, True, True), (1000000000, True, True),
                    (9200000000, True, False), (10200000000, False, False))
        for age, temporal, admissible in expected:
            decision = CLOCK.evaluate_lifecycle(
                certificate, self.context(certificate, age), self.plan,
                allow_candidate=True)
            self.assertEqual(temporal, decision["temporalValid"])
            self.assertEqual(admissible, decision["profileAdmissibleIfQualified"])

    def test_frozen_sixty_six_case_model_is_nine_accept_fifty_seven_reject(self):
        samples, issuance = self.material()
        candidate = CLOCK.build_certificate(samples, issuance, self.plan, "4" * 64)
        result = MODEL.run_model_matrix(candidate, self.plan)
        self.assertTrue(result["valid"])
        self.assertEqual(66, result["total"])
        self.assertEqual(9, result["accepted"])
        self.assertEqual(57, result["rejected"])
        self.assertEqual(3, result["oldV2Rejected"])

    def test_null_null_binding_cannot_fail_open(self):
        samples, issuance = self.material()
        certificate = CLOCK.build_certificate(
            samples, issuance, self.plan, "4" * 64, formal_qualification=True,
            qualification_report_sha256="5" * 64)
        context = self.context(certificate, 0)
        for name in ("studyRunId", "trialId", "planSha256",
                     "qualificationPlanSha256", "challengeNonce", "clientId",
                     "serverId", "clientBootId", "serverBootId",
                     "issuerBuildSha256", "verifierBuildSha256", "evidenceSha256"):
            certificate[name] = None
            context.pop(name, None)
        decision = CLOCK.evaluate_lifecycle(
            certificate, context, self.plan, allow_candidate=False,
            approved_report_sha256="5" * 64)
        self.assertFalse(decision["temporalValid"])
        self.assertIn("MISSING_CONSUMPTION_CONTEXT", decision["temporalReasons"])


class EvidenceParserTests(unittest.TestCase):
    def test_tcpdump_counts_are_exact(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tcpdump.log"
            path.write_text(
                "85 packets captured\n85 packets received by filter\n"
                "0 packets dropped by kernel\n", encoding="utf-8")
            errors = []
            result = PCAP.parse_tcpdump_log(path, errors)
            self.assertEqual([], errors)
            self.assertEqual({"captured": 85, "received": 85, "dropped": 0,
                              "receivedMinusCaptured": 0}, result)

    def test_hash_ledger_round_trip_and_non_object_rejection(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ledger.jsonl"
            ledger = LEDGER.HashLedger(path)
            ledger.append({"event": "ONE"})
            ledger.close()
            records, errors, head = LEDGER.read_and_verify(path)
            self.assertEqual(1, len(records))
            self.assertEqual([], errors)
            self.assertNotEqual(LEDGER.ZERO_HASH, head)
            bad = Path(directory) / "bad.jsonl"
            bad.write_text("[]\n", encoding="utf-8")
            _, bad_errors, _ = LEDGER.read_and_verify(bad)
            self.assertIn("record-not-object:1", bad_errors)


class QualificationReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = read_json("qualification-plan.json")

    def successful_analysis(self):
        return {
            "protocol": self.plan["protocol"],
            "version": self.plan["version"],
            "profileId": self.plan["profile"]["profileId"],
            "qualificationPlanSha256": self.plan["planSha256"],
            "v3bCompositionPlanSha256": self.plan["v3bCompositionPlanSha256"],
            "issuerBuildSha256": self.plan["issuerBuildSha256"],
            "verifierBuildSha256": self.plan["verifierBuildSha256"],
            "instrumentBuildSha256": self.plan["instrumentBuildSha256"],
            "studyRunId": "synthetic-report-test",
            "attemptOrdinal": 1,
            "qualifiedCases": [item["trialId"] for item in self.plan["trials"]],
            "candidateCertificatesValidated": 3,
            "formalCertificatesIssued": 0,
            "samplesValidated": 75,
            "wallMonotonicContinuityChecks": 150,
            "lifecycleObservationsValidated": 12,
            "payloadContinuityChecks": 150,
            "modelMatrix": {"total": 66, "accepted": 9, "rejected": 57,
                            "oldV2Rejected": 3, "valid": True},
            "errors": [],
            "analysisValid": True,
            "formalNetworkQualification": True,
            "reportEligible": True,
        }

    def test_report_create_write_and_activation_round_trip(self):
        report = REPORT.create_report(
            self.successful_analysis(), self.plan,
            rawEvidenceArchiveSha256="b" * 64,
            analysisSha256="c" * 64, selectedAttemptOrdinal=1, root=ROOT)
        self.assertTrue(report["formalNetworkQualification"])
        self.assertEqual("FRESH_CERTIFICATES_ONLY", report["activationPolicy"])
        with tempfile.TemporaryDirectory() as directory:
            report_path = Path(directory) / "report.json"
            sidecar = Path(directory) / "report.json.sha256"
            digest = REPORT.write_report(report, report_path, sidecar)
            activation = REPORT.load_approved_report(
                report_path, sidecar, self.plan, ROOT)
            self.assertTrue(activation["activated"])
            self.assertEqual(digest, activation["qualificationReportSha256"])

    def test_candidate_only_or_failed_analysis_cannot_create_report(self):
        analysis = self.successful_analysis()
        analysis["formalCertificatesIssued"] = 1
        with self.assertRaises(ValueError):
            REPORT.create_report(
                analysis, self.plan, rawEvidenceArchiveSha256="b" * 64,
                analysisSha256="c" * 64, root=ROOT)


class StaticBoundaryTests(unittest.TestCase):
    def test_no_native_monotonic_ns_dependency(self):
        for path in (ROOT / "common").glob("*.py"):
            self.assertNotIn("time.monotonic_ns", path.read_text(encoding="utf-8"), path.name)

    def test_no_formal_v3b_composition_runner(self):
        names = [path.name.lower() for path in (ROOT / "linux").glob("*")]
        self.assertFalse(any("composition" in name for name in names))

    def test_all_json_schemas_are_closed_objects(self):
        schemas = list((ROOT / "schemas").glob("*.json"))
        self.assertEqual(3, len(schemas))
        for path in schemas:
            schema = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual("object", schema["type"])
            self.assertFalse(schema["additionalProperties"])

    def test_server_finish_and_finalize_are_idempotent_and_bound(self):
        source = (ROOT / "common" / "clock_server.py").read_text(encoding="utf-8")
        for marker in ("finishDigest", "finishResponse", "FINALIZE_REPLAY",
                       "TRIAL_FINISH_REPLAY", "client-boot-binding",
                       "sample-request-digest", "sample-response-digest"):
            self.assertIn(marker, source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
