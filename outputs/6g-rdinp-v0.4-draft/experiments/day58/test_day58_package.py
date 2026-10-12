import importlib.util
import json
import struct
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def load_validator():
    spec = importlib.util.spec_from_file_location("day58_validator", str(ROOT / "validate_matrix.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


VALIDATOR = load_validator()


def write_jsonl(path, rows):
    path.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows), encoding="utf-8")


def write_pcap(path, trial_id, packet_count=2):
    data = bytearray(struct.pack("<IHHIIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1))
    payload = ("wire:" + trial_id).encode("utf-8")
    for index in range(packet_count):
        data.extend(struct.pack("<IIII", index + 1, 0, len(payload), len(payload)))
        data.extend(payload)
    path.write_bytes(bytes(data))


def create_synthetic_trial(directory, expected):
    trial_id = expected["trialId"]
    prefix = directory / trial_id
    (Path(str(prefix) + ".meta.json")).write_text(json.dumps(expected), encoding="utf-8")
    attempts = expected["B"] + 1
    start_ns = 100_000_000
    planned = [start_ns + index * 50_000_000 for index in range(attempts)]
    response_guard = start_ns + expected["B"] * 50_000_000 + 20_000_000 + 30_000_000 + 20_000_000
    terminal_deadline = response_guard + 20_000_000
    client = [{
        "event": "CLIENT_SCHEDULE",
        "transmissionId": trial_id,
        "boundedLosses": expected["B"],
        "maxAttempts": attempts,
        "retryMs": 50,
        "successMs": 30,
        "jSendMs": 20,
        "jRecvMs": 20,
        "jGuardMs": 20,
        "startNs": start_ns,
        "plannedSendNs": planned,
        "responseGuardNs": response_guard,
        "terminalDeadlineNs": terminal_deadline,
    }]
    for attempt in range(1, attempts + 1):
        client.append({
            "event": "CLIENT_SEND",
            "transmissionId": trial_id,
            "attempt": attempt,
            "plannedAtNs": planned[attempt - 1],
            "atNs": planned[attempt - 1],
            "sendJitterNs": 0,
        })
    accepted = attempts if expected["contractCase"] == "IN_BOUND" else None
    if accepted is not None:
        client.append({
            "event": "CLIENT_MATCHING_RESPONSE",
            "transmissionId": trial_id,
            "attempt": accepted,
            "atNs": planned[-1] + 10_000_000,
        })
    terminal_at = planned[-1] + 10_000_000 if accepted is not None else response_guard + 1_000_000
    client.append({
        "event": "CLIENT_TERMINAL",
        "transmissionId": trial_id,
        "outcome": expected["expectedOutcome"],
        "attemptsSent": attempts,
        "acceptedResponseAttempt": accepted,
        "maxSendJitterNs": 0,
        "guardDispatchJitterNs": 0 if accepted is None else None,
        "responseGuardNs": response_guard,
        "terminalDeadlineNs": terminal_deadline,
        "atNs": terminal_at,
    })
    write_jsonl(Path(str(prefix) + ".client.jsonl"), client)

    server = [{"event": "SERVER_READY", "atNs": 1}]
    echo_count = attempts if expected["direction"] == "RESPONSE" else (1 if accepted is not None else 0)
    if expected["direction"] == "RESPONSE":
        echo_attempts = range(1, attempts + 1)
    elif echo_count:
        echo_attempts = (attempts,)
    else:
        echo_attempts = ()
    for attempt in echo_attempts:
        server.append({
            "event": "SERVER_ECHO",
            "transmissionId": trial_id,
            "attempt": attempt,
            "atNs": 2000 + attempt,
        })
    server.append({"event": "SERVER_STOPPED", "atNs": 7000})
    write_jsonl(Path(str(prefix) + ".server.jsonl"), server)

    write_pcap(Path(str(prefix) + ".pcap"), trial_id)
    (Path(str(prefix) + ".tcpdump.log")).write_text(
        "2 packets captured\n2 packets received by filter\n0 packets dropped by kernel\n",
        encoding="utf-8",
    )
    (Path(str(prefix) + ".iptables-stats.txt")).write_text(
        "pkts bytes target prot opt in out source destination\n{} 100 DROP udp -- * * 0.0.0.0/0 0.0.0.0/0\n".format(expected["dropCount"]),
        encoding="utf-8",
    )
    (Path(str(prefix) + ".tc-stats.txt")).write_text(
        "qdisc netem 1: dev d58-rc root\nqdisc netem 2: dev d58-rs root\n",
        encoding="utf-8",
    )
    (Path(str(prefix) + ".conntrack.txt")).write_text("udp synthetic\n", encoding="utf-8")


class Day58PackageTests(unittest.TestCase):
    def test_matrix_is_fixed_balanced_and_unique(self):
        rows = VALIDATOR.expected_trials()
        self.assertEqual(36, len(rows))
        self.assertEqual(36, len({row["trialId"] for row in rows}))
        self.assertEqual(36, len({row["clientPort"] for row in rows}))
        for bounded_losses in (0, 1, 2):
            self.assertEqual(12, sum(row["B"] == bounded_losses for row in rows))
        for direction in ("REQUEST", "RESPONSE"):
            self.assertEqual(18, sum(row["direction"] == direction for row in rows))
        for contract_case in ("IN_BOUND", "B_PLUS_ONE"):
            self.assertEqual(18, sum(row["contractCase"] == contract_case for row in rows))

    def test_synthetic_oracle_accepts_all_four_semantic_shapes(self):
        representatives = []
        for direction in ("REQUEST", "RESPONSE"):
            for contract_case in ("IN_BOUND", "B_PLUS_ONE"):
                representatives.append(next(
                    row for row in VALIDATOR.expected_trials()
                    if row["B"] == 2 and row["direction"] == direction
                    and row["contractCase"] == contract_case and row["replicate"] == 1
                ))
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            for expected in representatives:
                create_synthetic_trial(directory, expected)
                result = VALIDATOR.validate_trial(directory, expected)
                self.assertTrue(result["valid"], result["errors"])

    def test_synthetic_oracle_rejects_wrong_terminal_outcome(self):
        expected = next(row for row in VALIDATOR.expected_trials() if row["B"] == 1)
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            create_synthetic_trial(directory, expected)
            path = directory / (expected["trialId"] + ".client.jsonl")
            rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            for row in rows:
                if row.get("event") == "CLIENT_TERMINAL":
                    row["outcome"] = "ASSUMPTION_BOUND_EXCEEDED" if expected["expectedOutcome"] == "RESPONSE_ACCEPTED" else "RESPONSE_ACCEPTED"
            write_jsonl(path, rows)
            result = VALIDATOR.validate_trial(directory, expected)
            self.assertFalse(result["valid"])
            self.assertTrue(any(error.startswith("outcome:") for error in result["errors"]))

    def test_linux_sources_remain_python36_compatible(self):
        for name in ("udp_absolute_client.py", "udp_trial_server.py"):
            text = (ROOT / "linux" / name).read_text(encoding="utf-8")
            self.assertNotIn("from __future__ import annotations", text)
            self.assertNotIn("time.monotonic_ns", text)
            self.assertNotRegex(text, r"\b(?:list|dict|tuple|set)\[")
            compile(text, name, "exec")

    def test_exact_loss_and_capture_safety_tokens(self):
        loss = (ROOT / "linux" / "apply-exact-loss.sh").read_text(encoding="utf-8")
        self.assertIn("--connbytes-dir original", loss)
        self.assertIn("--connbytes-dir reply", loss)
        self.assertNotIn("loss random", loss)
        start = (ROOT / "linux" / "start-capture.sh").read_text(encoding="utf-8")
        stop = (ROOT / "linux" / "stop-capture.sh").read_text(encoding="utf-8")
        self.assertIn("--immediate-mode", start)
        self.assertLess(stop.index("DRAIN_STABLE_SAMPLES"), stop.index('kill -INT "${PID}"'))
        self.assertNotIn("rm -rf", "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / "linux").glob("*.sh")))

    def test_timing_contract_is_encoded(self):
        client = (ROOT / "linux" / "udp_absolute_client.py").read_text(encoding="utf-8")
        self.assertIn("args.bounded_losses * retry_ns + j_send_ns + success_ns + j_recv_ns", client)
        self.assertIn("terminal_deadline_ns = response_guard_ns + j_guard_ns", client)
        self.assertIn('outcome = "LOCAL_SCHEDULER_OVERRUN"', client)

    def test_server_runtime_uses_system_python(self):
        preflight = (ROOT / "linux" / "preflight.sh").read_text(encoding="utf-8")
        trial = (ROOT / "linux" / "run-one-trial.sh").read_text(encoding="utf-8")
        packaging = (ROOT / "linux" / "validate-and-package.sh").read_text(encoding="utf-8")
        self.assertIn("PYTHON_BIN=/usr/bin/python3", preflight)
        self.assertEqual(2, trial.count("/usr/bin/python3"))
        self.assertIn("/usr/bin/python3 ./validate_matrix.py", packaging)


if __name__ == "__main__":
    unittest.main(verbosity=2)
