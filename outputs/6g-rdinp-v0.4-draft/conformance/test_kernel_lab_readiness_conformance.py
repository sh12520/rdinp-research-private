import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DAY = ROOT / "experiments" / "day57"
DATA = DAY / "data"


class KernelLabReadinessConformanceTests(unittest.TestCase):
    def test_D57_C01_environment_gate_follows_capabilities(self):
        value = json.loads((DATA / "environment-capability.json").read_text(encoding="utf-8-sig"))
        self.assertFalse(value["mutationPerformed"])
        if value["environmentReady"]:
            self.assertEqual(value["gate"], "READY_FOR_KERNEL_BASELINE")
        else:
            self.assertEqual(value["gate"], "BLOCKED_NO_LINUX_DISTRO_VIRTUALIZATION_OR_NET_ADMIN")

    def test_D57_C02_exact_loss_and_cleanup_are_auditable(self):
        loss = (DAY / "linux" / "apply-exact-loss.sh").read_text(encoding="utf-8")
        cleanup = (DAY / "linux" / "cleanup-netns.sh").read_text(encoding="utf-8")
        self.assertIn("--connbytes-dir original", loss)
        self.assertIn("--connbytes-dir reply", loss)
        self.assertIn("conntrack -D", loss)
        self.assertIn("for namespace in rdinp-c rdinp-r rdinp-s", cleanup)
        self.assertNotIn("ip -all netns delete", cleanup)

    def test_D57_C03_static_package_cannot_satisfy_kernel_evidence_gate(self):
        value = json.loads((DATA / "package-validation.json").read_text(encoding="utf-8"))
        environment = json.loads((DATA / "environment-capability.json").read_text(encoding="utf-8-sig"))
        self.assertTrue(value["staticValidationPassed"])
        if value["kernelBaselineExecuted"]:
            self.assertEqual((len(value["kernelEvidencePresent"]), value["kernelEvidenceGate"]), (5, "PASS"))
        elif len(value["kernelEvidencePresent"]) == 5:
            self.assertEqual(value["kernelEvidenceGate"], "BLOCKED_INVALID_EVIDENCE")
        elif value["kernelEvidencePresent"]:
            self.assertEqual(value["kernelEvidenceGate"], "BLOCKED_INCOMPLETE_EVIDENCE")
        elif environment["environmentReady"]:
            self.assertEqual(value["kernelEvidenceGate"], "READY_TO_RUN")
        else:
            self.assertEqual((len(value["kernelEvidencePresent"]), value["kernelEvidenceGate"]), (0, "BLOCKED_ENVIRONMENT"))

    def test_D57_C04_capture_and_server_are_ready_before_client_send(self):
        capture = (DAY / "linux" / "start-capture.sh").read_text(encoding="utf-8")
        baseline = (DAY / "linux" / "verify-empty-baseline.sh").read_text(encoding="utf-8")
        server = (DAY / "linux" / "udp_echo_server.py").read_text(encoding="utf-8")
        self.assertIn("grep -q 'listening on'", capture)
        self.assertIn('"event": "SERVER_READY"', server)
        self.assertLess(baseline.index("SERVER_READY=0"), baseline.index("udp_probe_client.py"))
        self.assertNotIn("sleep 0.2", baseline)

    def test_D57_C05_empty_evidence_files_cannot_pass(self):
        module_path = DAY / "validate_kernel_evidence.py"
        spec = importlib.util.spec_from_file_location("day57_evidence", module_path)
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as raw_directory:
            directory = Path(raw_directory)
            for suffix in module.EXPECTED_SUFFIXES:
                (directory / f"DAY57-EMPTY-BASELINE{suffix}").write_bytes(b"")
            result = module.validate_kernel_evidence(directory)
            self.assertFalse(result["valid"])
            self.assertTrue(result["errors"])

    def test_D57_C06_stale_evidence_is_rejected_before_fault_configuration(self):
        baseline = (DAY / "linux" / "verify-empty-baseline.sh").read_text(encoding="utf-8")
        self.assertIn("EXISTING_EVIDENCE", baseline)
        self.assertIn("refusing to overwrite stale baseline evidence", baseline)
        self.assertLess(baseline.index("EXISTING_EVIDENCE"), baseline.index("apply-exact-loss.sh"))

    def test_D57_C07_linux_probe_scripts_support_system_python36(self):
        for name in ("udp_echo_server.py", "udp_probe_client.py"):
            source = (DAY / "linux" / name).read_text(encoding="utf-8")
            self.assertNotIn("from __future__ import annotations", source)
            self.assertNotIn("list[", source)
            self.assertNotIn("dict[", source)
            self.assertNotIn("time.monotonic_ns", source)
            self.assertIn("int(time.monotonic() * 1_000_000_000)", source)

    def test_D57_C08_capture_stop_waits_for_bounded_observed_drain(self):
        start = (DAY / "linux" / "start-capture.sh").read_text(encoding="utf-8")
        stop = (DAY / "linux" / "stop-capture.sh").read_text(encoding="utf-8")
        self.assertIn("tcpdump --immediate-mode -i any -U", start)
        self.assertIn("PCAP_GLOBAL_HEADER_BYTES=24", stop)
        self.assertIn("DRAIN_STABLE_SAMPLES >= 2", stop)
        self.assertIn("capture drain deadline exceeded", stop)
        self.assertLess(stop.index("DRAIN_READY=0"), stop.index('kill -INT "${PID}"'))


if __name__ == "__main__":
    unittest.main()
