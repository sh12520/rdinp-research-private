#!/usr/bin/env python3
"""Static guardrails for the disposable, unfrozen host-runner splice."""
from pathlib import Path
import ast
import unittest


ROOT = Path(__file__).resolve().parent
HOST = ROOT / "host-candidate" / "common"


class HostCandidateSpliceStaticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = (HOST / "clock_client.py").read_text(encoding="utf-8")
        cls.server = (HOST / "clock_server.py").read_text(encoding="utf-8")

    def test_client_uses_chunked_finalize_before_lifecycle_observations(self):
        self.assertIn("V3B2FinalizeClient(phase_client, plan)", self.client)
        finalize_call = self.client.index("finalize_client.finalize(")
        lifecycle_loop = self.client.index("for expected in trial_plan[\"observations\"]:")
        self.assertLess(finalize_call, lifecycle_loop)
        self.assertIn("phase_client.route_background_datagram(payload, peer, phase)", self.client)
        self.assertIn("except PhaseResponseError as exc:", self.client)
        self.assertIn("control_attempts_sent = control_attempt", self.client)
        self.assertIn("finalizeDiagnostics=exc.diagnostics", self.client)
        self.assertIn("abortTerminalState=", self.client)
        self.assertEqual(self.client.count('"type": "B0_FINALIZE_REQUEST"'), 0)

    def test_client_response_registry_matches_preregistered_maximum(self):
        self.assertIn("max_registered_operations=REQUIRED_MAX_REGISTERED_OPERATIONS", self.client)
        self.assertIn("REQUIRED_MAX_REGISTERED_OPERATIONS", self.client)
        for field in (
                "finalizePhysicalRequestDatagrams", "finalizePhaseElapsedNs",
                "finalizeCertificateChunkCount", "finalizeSampleTranscriptSha256",
                "finalizeEvidenceSha256", "registeredOperationCount",
                "duplicateResponseCopies", "unmatchedResponses"):
            with self.subTest(field=field):
                self.assertIn(field, self.client)

    def test_server_routes_v3b2_before_legacy_version_gate(self):
        dispatch = self.server.index("v3b2_bridge.dispatch(")
        legacy_gate = self.server.index("message.get(\"version\") != VERSION")
        self.assertLess(dispatch, legacy_gate)
        self.assertIn("v3b2_bridge.register_probe_context(run_id, trial_id, state)", self.server)

    def test_server_disables_oversized_legacy_finalize(self):
        marker = self.server.index("SERVER_LEGACY_FINALIZE_DISABLED")
        fail_closed_continue = self.server.index("continue", marker)
        handler_start = self.server.index('if message_type == "B0_FINALIZE_REQUEST":')
        handler_end = self.server.index(
            'if message_type == "B0_CONSUME_REQUEST":', handler_start)
        handler = self.server[handler_start:handler_end]
        self.assertIn('"reason": "V3B2_FINALIZE_REQUIRED"', handler)
        self.assertEqual(handler.count("continue"), 1)
        self.assertNotIn("semantic_digest(message)", handler)
        self.assertNotIn("build_certificate(", handler)

    def test_server_counts_one_commit_transition_once(self):
        self.assertIn("v3b2_issued_trials = set()", self.server)
        self.assertIn('v3b2_result.get("status") == "RESPONDED"', self.server)
        self.assertIn('context_key[1] not in v3b2_issued_trials', self.server)
        self.assertIn('"event": "NONCE_BURNED"', self.server)
        self.assertIn('"finalizeTransferId": state.get("transferId")', self.server)

    def test_candidate_host_modules_parse(self):
        for path in sorted(HOST.glob("*.py")):
            with self.subTest(path=path.name):
                ast.parse(path.read_text(encoding="utf-8"), filename=str(path))

    def test_v3b2_support_modules_match_host_runner_copies(self):
        for name in (
                "rdinp_v3b2_clock_candidate_issuer.py",
                "rdinp_v3b2_datagram_endpoint.py",
                "rdinp_v3b2_finalize_client.py",
                "rdinp_v3b2_finalize_transfer_reference.py",
                "rdinp_v3b2_response_collector.py",
                "rdinp_v3b2_server_bridge.py",
                "rdinp_v3b2_server_router.py",
                "rdinp_v3b2_udp_phase_client.py",
                "rdinp-v3b0-finalize-transfer-v3b2.schema.json"):
            with self.subTest(module=name):
                self.assertEqual((ROOT / name).read_bytes(), (HOST / name).read_bytes())


if __name__ == "__main__":
    unittest.main(verbosity=2)
