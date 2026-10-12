#!/usr/bin/env python3
from __future__ import print_function

import json
import pathlib
import socket
import subprocess
import sys
import time


HERE = pathlib.Path(__file__).resolve().parent
OUTPUT = HERE / "smoke-output"


def free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def main():
    OUTPUT.mkdir(exist_ok=True)
    port = free_port()
    server_log = OUTPUT / "server.jsonl"
    certificate = OUTPUT / "certificate.json"
    server = subprocess.Popen([
        sys.executable, str(HERE / "clock_probe_server.py"),
        "--host", "127.0.0.1", "--port", str(port), "--requests", "3",
        "--clock-offset-ns", "3000000", "--output", str(server_log),
    ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    try:
        ready = server.stdout.readline().strip()
        if "CLOCK_SERVER_READY" not in ready:
            raise RuntimeError("server did not become ready: " + ready)
        client = subprocess.run([
            sys.executable, str(HERE / "clock_probe_client.py"),
            "--host", "127.0.0.1", "--port", str(port), "--samples", "3",
            "--spacing-ms", "10", "--timeout-ms", "1000",
            "--max-one-way-delay-ms", "50", "--timestamp-error-ms", "1",
            "--max-relative-drift-ppm", "20", "--valid-for-ms", "1000",
            "--profile-max-clock-offset-ms", "10", "--output", str(certificate),
        ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        if client.returncode != 0:
            raise RuntimeError("client failed: " + client.stdout + client.stderr)
        server.wait(timeout=5)
        if server.returncode != 0:
            raise RuntimeError("server failed: " + server.stderr.read())
        document = json.loads(certificate.read_text(encoding="utf-8"))
        if not document["valid"] or len(document["samples"]) != 3:
            raise RuntimeError("invalid loopback certificate")
        print(json.dumps({
            "status": "PASS", "evidenceClass": "LOOPBACK_IMPLEMENTATION_SMOKE_ONLY",
            "samples": 3,
            "certifiedAbsoluteOffsetAtExpiryNs": document["certifiedAbsoluteOffsetAtExpiryNs"],
        }, sort_keys=True))
        return 0
    finally:
        if server.poll() is None:
            server.terminate()
            server.wait(timeout=5)


if __name__ == "__main__":
    sys.exit(main())

