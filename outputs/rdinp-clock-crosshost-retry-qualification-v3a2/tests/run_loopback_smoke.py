#!/usr/bin/env python3
from __future__ import print_function

import argparse
import json
import pathlib
import subprocess
import sys
import tempfile
import time


ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "common"))

def wait_for_file(path, process, timeout_seconds):
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if path.is_file():
            return
        if process.poll() is not None:
            output, _ = process.communicate()
            raise RuntimeError("process exited before ready: " + output)
        time.sleep(0.02)
    raise RuntimeError("readiness timeout: " + str(path))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--formal-timing", action="store_true")
    args = parser.parse_args()
    source_plan = json.loads((ROOT / "qualification-plan.json").read_text(encoding="utf-8"))
    external_port = source_plan["externalUdpPort"]
    backend_port = source_plan["backendUdpPort"]
    with tempfile.TemporaryDirectory(prefix="rdinp-v3a-loopback-") as temporary:
        work = pathlib.Path(temporary)
        plan_path = work / "qualification-plan.json"
        plan_path.write_text(json.dumps(source_plan, indent=2, sort_keys=True) + "\n",
                             encoding="utf-8")
        host_data = work / "host-data"
        client_data = work / "client-data"
        host_data.mkdir()
        client_data.mkdir()
        server_ready = host_data / "server.ready"
        relay_ready = host_data / "relay.ready"
        server_command = [
            sys.executable, str(ROOT / "common" / "qualification_server.py"),
            "--host", "127.0.0.1", "--port", str(backend_port),
            "--plan", str(plan_path), "--ready-timeout-ms", str(source_plan["serverReadyTimeoutMs"]),
            "--session-timeout-ms", str(source_plan["hostSessionTimeoutMs"]),
            "--final-linger-ms", str(source_plan["serverFinalLingerMs"]),
            "--output-dir", str(host_data / "server"),
            "--ready-file", str(server_ready),
        ]
        relay_command = [
            sys.executable, str(ROOT / "common" / "loss_relay.py"),
            "--listen-host", "127.0.0.1", "--listen-port", str(external_port),
            "--server-host", "127.0.0.1", "--server-port", str(backend_port),
            "--plan", str(plan_path), "--ready-timeout-ms", str(source_plan["serverReadyTimeoutMs"]),
            "--session-timeout-ms", str(source_plan["hostSessionTimeoutMs"]),
            "--final-linger-ms", str(source_plan["relayFinalLingerMs"]),
            "--output-dir", str(host_data / "relay"),
            "--ready-file", str(relay_ready),
        ]
        server = subprocess.Popen(server_command, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, universal_newlines=True)
        relay = None
        try:
            wait_for_file(server_ready, server, 5.0)
            relay = subprocess.Popen(relay_command, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, universal_newlines=True)
            wait_for_file(relay_ready, relay, 5.0)
            client_command = [
                sys.executable, str(ROOT / "common" / "qualification_client.py"),
                "--host", "127.0.0.1", "--port", str(external_port),
                "--plan", str(plan_path),
                "--attempt-timeout-ms", str(source_plan["attemptTimeoutMs"]),
                "--trial-deadline-ms", str(source_plan["trialDeadlineMs"]),
                "--matrix-deadline-ms", str(source_plan["matrixDeadlineMs"]),
                "--spacing-ms", str(source_plan["interSampleSpacingMs"]),
                "--output-dir", str(client_data / "client"),
            ]
            client = subprocess.run(client_command, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, universal_newlines=True,
                                    timeout=150)
            server_output, _ = server.communicate(timeout=10)
            relay_output, _ = relay.communicate(timeout=10)
            if client.returncode != 0 or server.returncode != 0 or relay.returncode != 0:
                raise RuntimeError("client=%d server=%d relay=%d\n%s\n%s\n%s" %
                                   (client.returncode, server.returncode, relay.returncode,
                                    client.stdout, server_output, relay_output))
            manifest_hash = __import__("hashlib").sha256(
                (ROOT / "study-manifest.json").read_bytes()).hexdigest()
            (client_data / "client-run.meta").write_text(
                "clientExitCode=0\npackageManifestSha256=%s\nattemptOrdinal=1\n" % manifest_hash,
                encoding="ascii")
            (host_data / "host-run.meta").write_text(
                "serverExitCode=0\nrelayExitCode=0\npackageManifestSha256=%s\nattemptOrdinal=1\n" %
                manifest_hash, encoding="ascii")
            (client_data / "client-context.txt").write_text(
                "osFamily=Loopback\nmachineIdSha256=loopback\n", encoding="ascii")
            (host_data / "host-context.txt").write_text(
                "osFamily=Loopback\nmachineIdSha256=loopback\n", encoding="ascii")
            analysis_path = work / "qualification-analysis.json"
            analysis_command = [
                sys.executable, str(ROOT / "analyze_qualification.py"),
                "--plan", str(plan_path), "--client-data", str(client_data),
                "--host-data", str(host_data), "--output", str(analysis_path),
            ]
            analysis = subprocess.run(analysis_command, stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT, universal_newlines=True,
                                      timeout=10)
            if analysis.returncode != 0:
                raise RuntimeError("analysis failed: " + analysis.stdout)
            result = json.loads(analysis_path.read_text(encoding="utf-8"))
            if (not result["analysisValid"] or
                    not result["protocolBehaviorConformance"] or
                    not result["instrumentFidelity"] or
                    result["runClassification"] != "ELIGIBLE_CONFIRMATORY_RUN" or
                    result["applicationRelayRetryQualification"] or
                    result["crossHostEnvironmentVerified"]):
                raise RuntimeError("unexpected invalid analysis")
            print(json.dumps({
                "analysisValid": result["analysisValid"],
                "formalClockQualification": result["formalClockQualification"],
                "mode": "fixed-plan-loopback",
                "gates": result["gates"],
                "terminalDistribution": result["terminalDistribution"],
                "trials": result["observedClientTrials"],
            }, sort_keys=True))
            return 0
        finally:
            if relay is not None and relay.poll() is None:
                relay.terminate()
                relay.wait(timeout=3)
            if server.poll() is None:
                server.terminate()
                server.wait(timeout=3)


if __name__ == "__main__":
    sys.exit(main())
