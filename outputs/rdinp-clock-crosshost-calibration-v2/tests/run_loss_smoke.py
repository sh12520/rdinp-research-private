#!/usr/bin/env python3
from __future__ import print_function

import json
import pathlib
import select
import socket
import subprocess
import sys
import tempfile
import threading
import time


ROOT = pathlib.Path(__file__).resolve().parents[1]


def free_udp_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


class LossRelay(threading.Thread):
    def __init__(self, listen_port, server_port):
        threading.Thread.__init__(self)
        self.daemon = True
        self.listen_port = listen_port
        self.server_port = server_port
        self.stop_requested = threading.Event()
        self.client_address = None
        self.dropped_requests = []
        self.dropped_responses = []
        self.downstream = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.downstream.bind(("127.0.0.1", listen_port))
        self.upstream = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.upstream.bind(("127.0.0.1", 0))

    def run(self):
        while not self.stop_requested.is_set():
            readable, _, _ = select.select([self.downstream, self.upstream], [], [], 0.05)
            for sock in readable:
                payload, address = sock.recvfrom(8192)
                try:
                    message = json.loads(payload.decode("utf-8"))
                except ValueError:
                    continue
                if sock is self.downstream:
                    self.client_address = address
                    key = (message.get("sequence"), message.get("attempt"))
                    if (message.get("type") == "CLOCK_PROBE_REQUEST" and
                            key in ((2, 1), (2, 2))):
                        self.dropped_requests.append(key)
                        continue
                    self.upstream.sendto(payload, ("127.0.0.1", self.server_port))
                else:
                    key = (message.get("sequence"), message.get("attempt"))
                    if (message.get("type") == "CLOCK_PROBE_RESPONSE" and
                            key in ((4, 1), (4, 2))):
                        self.dropped_responses.append(key)
                        continue
                    if self.client_address is not None:
                        self.downstream.sendto(payload, self.client_address)

    def close(self):
        self.stop_requested.set()
        self.join(1.0)
        self.downstream.close()
        self.upstream.close()


def main():
    server_port = free_udp_port()
    relay_port = free_udp_port()
    with tempfile.TemporaryDirectory(prefix="rdinp-clock-v2-loss-smoke-") as temporary:
        work = pathlib.Path(temporary)
        server_command = [
            sys.executable, str(ROOT / "common" / "clock_probe_server.py"),
            "--host", "127.0.0.1", "--port", str(server_port),
            "--expected-samples", "5", "--burst-bound", "2",
            "--ready-timeout-ms", "10000", "--session-timeout-ms", "5000",
            "--finish-linger-ms", "500",
            "--events-output", str(work / "server-events.jsonl"),
            "--summary-output", str(work / "server-summary.json"),
        ]
        server = subprocess.Popen(server_command, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, universal_newlines=True)
        ready = server.stdout.readline().strip()
        if "CLOCK_SERVER_READY" not in ready:
            raise RuntimeError("server did not become ready: " + ready)

        relay = LossRelay(relay_port, server_port)
        relay.start()
        client_command = [
            sys.executable, str(ROOT / "common" / "clock_probe_client.py"),
            "--host", "127.0.0.1", "--port", str(relay_port),
            "--samples", "5", "--burst-bound", "2",
            "--attempt-timeout-ms", "80", "--spacing-ms", "5",
            "--overall-deadline-ms", "5000", "--max-one-way-delay-ms", "20",
            "--timestamp-error-ms", "2", "--max-relative-drift-ppm", "100",
            "--valid-for-ms", "1000", "--profile-max-clock-offset-ms", "100",
            "--initiator-id", "loss-smoke-client", "--responder-id", "loss-smoke-server",
            "--certificate-output", str(work / "client-certificate.json"),
            "--events-output", str(work / "client-events.jsonl"),
        ]
        client = subprocess.run(client_command, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, universal_newlines=True)
        server_tail, _ = server.communicate(timeout=8)
        relay.close()
        if client.returncode != 0 or server.returncode != 0:
            raise RuntimeError("client=%d server=%d\n%s\n%s" %
                               (client.returncode, server.returncode,
                                client.stdout, ready + "\n" + server_tail))

        analysis_command = [
            sys.executable, str(ROOT / "analyze_calibration.py"),
            "--certificate", str(work / "client-certificate.json"),
            "--client-events", str(work / "client-events.jsonl"),
            "--server-events", str(work / "server-events.jsonl"),
            "--server-summary", str(work / "server-summary.json"),
            "--output", str(work / "calibration-analysis.json"),
        ]
        analysis_process = subprocess.run(analysis_command, stdout=subprocess.PIPE,
                                          stderr=subprocess.STDOUT, universal_newlines=True)
        if analysis_process.returncode != 0:
            raise RuntimeError("analysis failed: " + analysis_process.stdout)
        certificate = json.loads((work / "client-certificate.json").read_text(encoding="utf-8"))
        analysis = json.loads((work / "calibration-analysis.json").read_text(encoding="utf-8"))
        attempts = dict((item["sequence"], item["successfulAttempt"])
                        for item in certificate["sampleAttemptCounts"])
        if attempts.get(2) != 3 or attempts.get(4) != 3:
            raise RuntimeError("unexpected retry attempts: " + repr(attempts))
        if analysis["requestLossLowerBound"] != 2 or analysis["responseLossOpportunities"] != 2:
            raise RuntimeError("cross-layer loss classification failed")
        result = {
            "valid": certificate["valid"] and analysis["analysisValid"],
            "samples": certificate["observedSamples"],
            "probeAttempts": certificate["totalProbeAttempts"],
            "requestDropsInjected": relay.dropped_requests,
            "responseDropsInjected": relay.dropped_responses,
            "sequence2SuccessfulAttempt": attempts[2],
            "sequence4SuccessfulAttempt": attempts[4],
            "requestLossLowerBound": analysis["requestLossLowerBound"],
            "responseLossOpportunities": analysis["responseLossOpportunities"],
            "serverTerminationReason": analysis["serverTerminationReason"],
        }
        print(json.dumps(result, sort_keys=True))
        return 0 if result["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
