#!/usr/bin/env python3
from __future__ import print_function

import json
import pathlib
import socket
import subprocess
import sys
import tempfile
import time


ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "common"))

from plan import PROTOCOL, VERSION, load_plan


def wire(document):
    return json.dumps(document, sort_keys=True, separators=(",", ":")).encode("utf-8")


def receive(sock):
    payload, _ = sock.recvfrom(65535)
    return json.loads(payload.decode("utf-8"))


def wait_for_file(path, process, timeout_seconds):
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if path.is_file():
            return
        if process.poll() is not None:
            output, _ = process.communicate()
            raise RuntimeError("server exited before ready: " + output)
        time.sleep(0.02)
    raise RuntimeError("server readiness timeout")


def main():
    plan = load_plan(ROOT / "qualification-plan.json")
    trial = plan["trials"][0]
    run_id = "v3a2-abort-smoke"
    probe_id = "%s:%s" % (run_id, trial["trialId"])
    port_probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    port_probe.bind(("127.0.0.1", 0))
    port = port_probe.getsockname()[1]
    port_probe.close()
    with tempfile.TemporaryDirectory(prefix="rdinp-v3a2-abort-") as temporary:
        work = pathlib.Path(temporary)
        ready = work / "server.ready"
        output = work / "server"
        command = [
            sys.executable, str(ROOT / "common" / "qualification_server.py"),
            "--host", "127.0.0.1", "--port", str(port),
            "--plan", str(ROOT / "qualification-plan.json"),
            "--ready-timeout-ms", "5000", "--session-timeout-ms", "5000",
            "--final-linger-ms", "100", "--output-dir", str(output),
            "--ready-file", str(ready),
        ]
        server = subprocess.Popen(command, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT,
                                  universal_newlines=True)
        client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        client.settimeout(1.0)
        try:
            wait_for_file(ready, server, 3.0)
            start = {
                "protocol": PROTOCOL, "version": VERSION,
                "type": "QUAL_TRIAL_START", "studyRunId": run_id,
                "trialId": trial["trialId"], "probeId": probe_id,
                "planSha256": plan["planSha256"],
                "scenario": trial["scenario"],
                "repetition": trial["repetition"], "controlAttempt": 1,
            }
            client.sendto(wire(start), ("127.0.0.1", port))
            start_ack = receive(client)
            if start_ack.get("accepted") is not True:
                raise RuntimeError("start rejected")
            for sequence in range(1, 26):
                if sequence == 13:
                    continue
                request = {
                    "protocol": PROTOCOL, "version": VERSION,
                    "type": "CLOCK_PROBE_REQUEST", "studyRunId": run_id,
                    "trialId": trial["trialId"], "probeId": probe_id,
                    "sequence": sequence, "attempt": 1,
                    "clientSendMonotonicNs": str(sequence),
                }
                client.sendto(wire(request), ("127.0.0.1", port))
                response = receive(client)
                if (response.get("type") != "CLOCK_PROBE_RESPONSE" or
                        response.get("sequence") != sequence):
                    raise RuntimeError("unexpected probe response")
            finish = {
                "protocol": PROTOCOL, "version": VERSION,
                "type": "QUAL_TRIAL_FINISH", "studyRunId": run_id,
                "trialId": trial["trialId"], "probeId": probe_id,
                "terminal": trial["expectedTerminal"],
                "successfulTargetAttempt": trial["expectedSuccessfulAttempt"],
                "completedSequences": list(range(1, 26)),
                "clientProbeSends": 25, "clientTimeouts": 1,
                "terminalDeclaredMonotonicNs": "1", "controlAttempt": 1,
            }
            client.sendto(wire(finish), ("127.0.0.1", port))
            finish_ack = receive(client)
            if finish_ack.get("accepted") is not False:
                raise RuntimeError("finish unexpectedly accepted")
            if "SERVER_REQUEST_MULTISET_MISMATCH" not in finish_ack.get("reasonCodes", []):
                raise RuntimeError("missing diagnostic reason")
            abort = {
                "protocol": PROTOCOL, "version": VERSION,
                "type": "QUAL_MATRIX_ABORT", "studyRunId": run_id,
                "planSha256": plan["planSha256"],
                "trialId": trial["trialId"], "probeId": probe_id,
                "failureClass": "INSTRUMENT_FIDELITY_INVALID_CONFIRMATORY_RUN",
                "reasonCodes": finish_ack["reasonCodes"],
                "counts": finish_ack["counts"],
                "diffDigest": finish_ack["diffDigest"], "controlAttempt": 1,
            }
            client.sendto(wire(abort), ("127.0.0.1", port))
            abort_ack = receive(client)
            if not (abort_ack.get("accepted") is True and
                    abort_ack.get("aborted") is True):
                raise RuntimeError("abort not acknowledged")
            server_output, _ = server.communicate(timeout=3)
            if server.returncode != 1:
                raise RuntimeError("abort server exit=%d\n%s" %
                                   (server.returncode, server_output))
            summary = json.loads((output / "server-summary.json").read_text(
                encoding="utf-8"))
            if (summary.get("valid") is not False or
                    summary.get("aborted") is not True or
                    summary.get("terminationReason") != "abort-linger-complete"):
                raise RuntimeError("unexpected abort summary")
            print(json.dumps({
                "abortAcknowledged": True,
                "diffDigest": finish_ack["diffDigest"],
                "reasonCodes": finish_ack["reasonCodes"],
                "serverExit": server.returncode,
                "valid": False,
            }, sort_keys=True))
            return 0
        finally:
            client.close()
            if server.poll() is None:
                server.terminate()
                server.wait(timeout=2)


if __name__ == "__main__":
    sys.exit(main())
