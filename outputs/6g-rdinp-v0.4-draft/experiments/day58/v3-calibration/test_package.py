import importlib.util
import json
import struct
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def load_validator():
    spec = importlib.util.spec_from_file_location("v3cal_validator", str(ROOT / "validate_calibration.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


VALIDATOR = load_validator()


def write_jsonl(path, rows):
    path.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows), encoding="utf-8")


def write_pcap(path, trial_id):
    payload = trial_id.encode("utf-8")
    raw = bytearray(struct.pack("<IHHIIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1))
    for index in range(2):
        raw.extend(struct.pack("<IIII", index + 1, 0, len(payload), len(payload)))
        raw.extend(payload)
    path.write_bytes(bytes(raw))


def synthetic(directory, expected):
    prefix = directory / expected["trialId"]
    Path(str(prefix) + ".meta.json").write_text(json.dumps(expected), encoding="utf-8")
    survivors = list(range(expected["N"] + 1, 5))
    client = [{"event": "CLIENT_SEND", "trialId": expected["trialId"], "attempt": attempt} for attempt in range(1, 5)]
    client.extend({"event": "CLIENT_RESPONSE", "trialId": expected["trialId"], "attempt": attempt} for attempt in survivors)
    client.append({"event": "CLIENT_DONE", "trialId": expected["trialId"]})
    write_jsonl(Path(str(prefix) + ".client.jsonl"), client)
    echo_attempts = survivors if expected["direction"] == "REQUEST" else [1, 2, 3, 4]
    server = [{"event": "SERVER_READY"}]
    server.extend({"event": "SERVER_ECHO", "trialId": expected["trialId"], "attempt": attempt} for attempt in echo_attempts)
    server.append({"event": "SERVER_STOPPED"})
    write_jsonl(Path(str(prefix) + ".server.jsonl"), server)
    write_pcap(Path(str(prefix) + ".pcap"), expected["trialId"])
    Path(str(prefix) + ".tcpdump.log").write_text("2 packets captured\n2 packets received by filter\n0 packets dropped by kernel\n", encoding="utf-8")
    Path(str(prefix) + ".iptables-stats.txt").write_text("{} 10 DROP udp\n".format(expected["N"]), encoding="utf-8")
    Path(str(prefix) + ".tc-stats.txt").write_text("qdisc netem 1: dev d32-rc\nqdisc netem 2: dev d32-rs\n", encoding="utf-8")
    Path(str(prefix) + ".conntrack.txt").write_text("synthetic\n", encoding="utf-8")


class CalibrationPackageTests(unittest.TestCase):
    def test_matrix_is_fixed_balanced_and_unique(self):
        rows = VALIDATOR.expected_trials()
        self.assertEqual(24, len(rows))
        self.assertEqual(24, len({row["trialId"] for row in rows}))
        self.assertEqual(24, len({row["clientPort"] for row in rows}))
        for count in range(4):
            self.assertEqual(6, sum(row["N"] == count for row in rows))
        for direction in ("REQUEST", "RESPONSE"):
            self.assertEqual(12, sum(row["direction"] == direction for row in rows))

    def test_both_directions_validate_for_n3(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            for direction in ("REQUEST", "RESPONSE"):
                expected = next(row for row in VALIDATOR.expected_trials() if row["N"] == 3 and row["direction"] == direction and row["replicate"] == 1)
                synthetic(directory, expected)
                result = VALIDATOR.validate_trial(directory, expected)
                self.assertTrue(result["valid"], result["errors"])

    def test_tcpdump_parser_accepts_singular(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "tcpdump.log"
            path.write_text("1 packet captured\n1 packet received by filter\n0 packets dropped by kernel\n", encoding="utf-8")
            errors = []
            self.assertEqual({"captured": 1, "received": 1, "dropped": 0}, VALIDATOR.tcpdump_counts(path, errors))
            self.assertEqual([], errors)

    def test_runtime_python_is_36_compatible(self):
        for name in ("udp_calibration_client.py", "udp_calibration_server.py"):
            text = (ROOT / "linux" / name).read_text(encoding="utf-8")
            self.assertNotIn("time.monotonic_ns", text)
            self.assertNotIn("from __future__ import annotations", text)
            compile(text, name, "exec")

    def test_injector_has_no_connbytes_dependency(self):
        text = (ROOT / "linux" / "apply-token-bucket-loss.sh").read_text(encoding="utf-8")
        self.assertIn("--limit 1/hour", text)
        self.assertIn('LIMIT_PLACEHOLDER', text.replace('"${N}"', 'LIMIT_PLACEHOLDER'))
        self.assertNotIn("connbytes", text)
        self.assertNotIn("loss random", text)

    def test_all_bursts_are_probed_before_matrix(self):
        setup = (ROOT / "linux" / "setup-netns.sh").read_text(encoding="utf-8")
        runner = (ROOT / "linux" / "run-calibration-once.sh").read_text(encoding="utf-8")
        self.assertIn("for burst in 1 2 3", setup)
        self.assertIn("--limit 1/hour", setup)
        self.assertLess(runner.index('bash "${SCRIPT_DIR}/setup-netns.sh"'), runner.index('bash "${SCRIPT_DIR}/run-calibration-matrix.sh"'))

    def test_orchestration_returns_data_ownership(self):
        text = (ROOT / "linux" / "run-calibration-once.sh").read_text(encoding="utf-8")
        self.assertIn('chown "${OWNER_UID}:${OWNER_GID}" "${DATA_DIR}"', text)
        self.assertNotIn("rm -rf", "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / "linux").glob("*.sh")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
