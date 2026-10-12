#!/usr/bin/env python3
"""One-trial localhost smoke of the disposable cloned B0 host runners.

This test uses a shortened, synthetic plan, direct localhost UDP, no loss relay,
and a stub server boot identifier. It is not a preregistered or formal run.
"""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parent


CHILD = r'''
import json
import pathlib
import socket as real_socket
import sys
import tempfile
import threading
import time

prototype = pathlib.Path(sys.argv[1]).resolve()
host_root = prototype / "host-candidate"
common = host_root / "common"
sys.path.insert(0, str(common))

import clock_client
import clock_server
import plan as plan_module

plan = json.loads((prototype / "qualification-plan.json").read_text(encoding="utf-8"))
port_socket = real_socket.socket(real_socket.AF_INET, real_socket.SOCK_DGRAM)
port_socket.bind(("127.0.0.1", 0))
port = port_socket.getsockname()[1]
port_socket.close()
plan["externalUdpPort"] = port
plan["backendUdpPort"] = port
plan["trials"] = [plan["trials"][0]]
plan["trials"][0]["observations"] = [dict(plan["trials"][0]["observations"][0])]
plan["trialCount"] = 1
plan["liveObservationCount"] = 1
plan["serverReadyTimeoutMs"] = 10000
plan["hostSessionTimeoutMs"] = 6000
plan["serverFinalLingerMs"] = 100
plan["matrixDeadlineMs"] = 20000
plan["perCertificateDeadlineMs"] = 10000
plan["planSha256"] = plan_module.plan_digest(plan)
clock_server.load_plan = lambda unused_path: plan
clock_client.load_plan = lambda unused_path: plan
clock_server.read_boot_id = lambda: "local-smoke-server-boot"

sockets = []
class TrackedSocketModule(object):
    def __getattr__(self, name):
        return getattr(real_socket, name)
    def socket(self, *args, **kwargs):
        result = real_socket.socket(*args, **kwargs)
        sockets.append(result)
        return result
clock_server.socket = TrackedSocketModule()

server_result = []
server_errors = []
server_output = pathlib.Path(sys.argv[2]).resolve()
server_dir = server_output / "server"
client_dir = server_output / "client"
ready_file = server_output / "server-ready"
dummy_plan = prototype / "qualification-plan.json"

def run_server():
    previous_argv = sys.argv[:]
    sys.argv = ["clock_server.py", "--host", "127.0.0.1", "--port", str(port),
                "--plan", str(dummy_plan),
                "--ready-timeout-ms", str(plan["serverReadyTimeoutMs"]),
                "--session-timeout-ms", str(plan["hostSessionTimeoutMs"]),
                "--final-linger-ms", str(plan["serverFinalLingerMs"]),
                "--output-dir", str(server_dir), "--ready-file", str(ready_file)]
    try:
        server_result.append(clock_server.main())
    except BaseException as exc:
        server_errors.append(repr(exc))
    finally:
        sys.argv = previous_argv

thread = threading.Thread(target=run_server, name="cloned-host-server-smoke", daemon=True)
thread.start()
ready_deadline = time.monotonic() + 8.0
while not ready_file.exists():
    if server_errors or not thread.is_alive() or time.monotonic() >= ready_deadline:
        for sock in sockets:
            try:
                sock.close()
            except OSError:
                pass
        thread.join(timeout=2.0)
        raise RuntimeError("server did not become ready: %r" % server_errors)
    time.sleep(0.01)

previous_argv = sys.argv[:]
sys.argv = ["clock_client.py", "--host", "127.0.0.1", "--port", str(port),
            "--plan", str(dummy_plan), "--attempt-timeout-ms", str(plan["attemptTimeoutMs"]),
            "--matrix-deadline-ms", str(plan["matrixDeadlineMs"]),
            "--spacing-ms", str(plan["interSampleSpacingMs"]),
            "--attempt-ordinal", "1", "--client-id", "local-smoke-client",
            "--client-boot-id", "local-smoke-client-boot", "--output-dir", str(client_dir)]
try:
    client_result = clock_client.main()
finally:
    sys.argv = previous_argv

thread.join(timeout=8.0)
if thread.is_alive():
    for sock in sockets:
        try:
            sock.close()
        except OSError:
            pass
    thread.join(timeout=2.0)
if thread.is_alive():
    raise RuntimeError("cloned server thread did not terminate")
if server_errors:
    raise RuntimeError("cloned server raised: %r" % server_errors)
if client_result != 0 or server_result != [0]:
    raise RuntimeError("runner exit statuses client=%r server=%r" % (client_result, server_result))

client_summary = json.loads((client_dir / "client-summary.json").read_text(encoding="utf-8"))
server_summary = json.loads((server_dir / "server-summary.json").read_text(encoding="utf-8"))
assert client_summary["valid"] is True, client_summary
assert client_summary["observedTrials"] == 1, client_summary
assert client_summary["observedLifecycleEvaluations"] == 1, client_summary
assert client_summary["v3b2Finalize"]["requestDatagramsSent"] == 3 * client_summary["v3b2Finalize"]["logicalOperations"], client_summary
assert server_summary["valid"] is True, server_summary
assert server_summary["counters"]["certificateCandidatesIssued"] == 1, server_summary
assert server_summary["counters"]["nonceBurned"] == 1, server_summary
assert server_summary["counters"]["lifecycleEvaluations"] == 1, server_summary
print("HOST_CANDIDATE_LOOPBACK_SMOKE=PASS " + json.dumps({
    "claim": "one-trial direct localhost software smoke only; not a qualification result",
    "clientValid": client_summary["valid"],
    "serverValid": server_summary["valid"],
    "finalizeLogicalOperations": client_summary["v3b2Finalize"]["logicalOperations"],
    "finalizeRequestDatagrams": client_summary["v3b2Finalize"]["requestDatagramsSent"],
    "candidateCertificatesIssued": server_summary["counters"]["certificateCandidatesIssued"],
    "nonceBurned": server_summary["counters"]["nonceBurned"],
}, sort_keys=True))
'''


class HostCandidateRunnerLoopbackTests(unittest.TestCase):
    def test_cloned_server_and_client_complete_one_synthetic_trial(self):
        with tempfile.TemporaryDirectory(prefix="rdinp-host-smoke-") as output:
            completed = subprocess.run(
                [sys.executable, "-c", CHILD, str(ROOT), output],
                cwd=str(ROOT),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                universal_newlines=True,
                timeout=20,
            )
            self.assertEqual(completed.returncode, 0, completed.stdout)
            self.assertIn("HOST_CANDIDATE_LOOPBACK_SMOKE=PASS", completed.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
