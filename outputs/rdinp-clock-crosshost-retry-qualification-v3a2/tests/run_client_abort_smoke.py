#!/usr/bin/env python3
from __future__ import print_function

import hashlib
import json
import pathlib
import socket
import subprocess
import sys
import tempfile
import threading
import time


ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "common"))

from plan import PROTOCOL, VERSION, load_plan


def wire(document):
    return json.dumps(document, sort_keys=True, separators=(",", ":")).encode("utf-8")


def main():
    plan = load_plan(ROOT / "qualification-plan.json")
    trial = plan["trials"][0]
    server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    server.bind(("127.0.0.1", 0))
    server.settimeout(5.0)
    port = server.getsockname()[1]
    outcome = {"error": None, "abortSeen": False}

    def serve():
        try:
            while True:
                payload, address = server.recvfrom(65535)
                message = json.loads(payload.decode("utf-8"))
                common = {
                    "protocol": PROTOCOL, "version": VERSION,
                    "studyRunId": message.get("studyRunId"),
                    "trialId": message.get("trialId"),
                    "probeId": message.get("probeId"),
                    "controlAttempt": message.get("controlAttempt"),
                }
                if message.get("type") == "QUAL_TRIAL_START":
                    response = dict(common)
                    response.update({"type": "QUAL_TRIAL_START_ACK",
                                     "accepted": True,
                                     "planSha256": plan["planSha256"]})
                elif message.get("type") == "CLOCK_PROBE_REQUEST":
                    response = dict(common)
                    response.update({
                        "type": "CLOCK_PROBE_RESPONSE",
                        "sequence": message["sequence"],
                        "attempt": message["attempt"],
                        "clientSendMonotonicNs": message["clientSendMonotonicNs"],
                        "serverReceiveUnixNs": "1",
                        "serverReceiveMonotonicNs": "1",
                        "serverSendUnixNs": "2",
                        "serverSendMonotonicNs": "2",
                    })
                elif message.get("type") == "QUAL_TRIAL_FINISH":
                    counts = {"expectedServerReceives": 25,
                              "observedServerReceives": 24}
                    reasons = ["SERVER_REQUEST_MULTISET_MISMATCH"]
                    digest = hashlib.sha256(wire({"synthetic": "gap"})).hexdigest()
                    response = dict(common)
                    response.update({
                        "type": "QUAL_TRIAL_FINISH_ACK", "accepted": False,
                        "failureClass": "INSTRUMENT_FIDELITY_INVALID",
                        "reasonCodes": reasons, "counts": counts,
                        "diffDigest": digest,
                    })
                elif message.get("type") == "QUAL_MATRIX_ABORT":
                    outcome["abortSeen"] = True
                    response = dict(common)
                    response.update({
                        "type": "QUAL_MATRIX_ABORT_ACK", "accepted": True,
                        "aborted": True, "planSha256": plan["planSha256"],
                        "failureClass": message["failureClass"],
                        "diffDigest": message["diffDigest"],
                    })
                    server.sendto(wire(response), address)
                    return
                else:
                    raise RuntimeError("unexpected message: " + str(message.get("type")))
                server.sendto(wire(response), address)
        except Exception as exc:
            outcome["error"] = str(exc)

    thread = threading.Thread(target=serve)
    thread.daemon = True
    thread.start()
    with tempfile.TemporaryDirectory(prefix="rdinp-v3a2-client-abort-") as temporary:
        output = pathlib.Path(temporary) / "client"
        command = [
            sys.executable, str(ROOT / "common" / "qualification_client.py"),
            "--host", "127.0.0.1", "--port", str(port),
            "--plan", str(ROOT / "qualification-plan.json"),
            "--attempt-timeout-ms", "100", "--trial-deadline-ms", "3000",
            "--matrix-deadline-ms", "5000", "--spacing-ms", "0",
            "--output-dir", str(output),
        ]
        client = subprocess.run(command, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT,
                                universal_newlines=True, timeout=8)
        thread.join(timeout=2)
        server.close()
        if outcome["error"]:
            raise RuntimeError(outcome["error"])
        if client.returncode != 1:
            raise RuntimeError("client exit=%d\n%s" %
                               (client.returncode, client.stdout))
        summary = json.loads((output / "client-summary.json").read_text(
            encoding="utf-8"))
        records = [json.loads(line) for line in
                   (output / "client-trials.jsonl").read_text(
                       encoding="utf-8").splitlines() if line.strip()]
        if not outcome["abortSeen"] or not summary.get("abortAcknowledged"):
            raise RuntimeError("client did not complete abort handshake")
        if summary.get("runClassification") != \
                "INSTRUMENT_FIDELITY_INVALID_CONFIRMATORY_RUN":
            raise RuntimeError("unexpected run classification")
        if len(records) != 1 or records[0].get("protocolBehaviorConformance") is not True:
            raise RuntimeError("protocol behavior result was not preserved")
        print(json.dumps({
            "abortAcknowledged": summary["abortAcknowledged"],
            "clientExit": client.returncode,
            "instrumentFidelityValid": records[0]["instrumentFidelityValid"],
            "protocolBehaviorConformance": records[0]["protocolBehaviorConformance"],
            "runClassification": summary["runClassification"],
        }, sort_keys=True))
        return 0


if __name__ == "__main__":
    sys.exit(main())
