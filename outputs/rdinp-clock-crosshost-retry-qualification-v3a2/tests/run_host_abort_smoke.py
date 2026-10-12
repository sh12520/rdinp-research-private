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


def free_port():
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    return port


def wait_ready(path, process):
    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline:
        if path.is_file():
            return
        if process.poll() is not None:
            output, _ = process.communicate()
            raise RuntimeError("process exited before ready: " + output)
        time.sleep(0.02)
    raise RuntimeError("readiness timeout")


def receive(sock):
    payload, _ = sock.recvfrom(65535)
    return json.loads(payload.decode("utf-8"))


def main():
    plan = load_plan(ROOT / "qualification-plan.json")
    trial = plan["trials"][0]
    run_id = "v3a2-host-abort-smoke"
    probe_id = "%s:%s" % (run_id, trial["trialId"])
    server_port = free_port()
    relay_port = free_port()
    with tempfile.TemporaryDirectory(prefix="rdinp-v3a2-host-abort-") as temporary:
        work = pathlib.Path(temporary)
        server_ready = work / "server.ready"
        relay_ready = work / "relay.ready"
        server_output = work / "server"
        relay_output = work / "relay"
        server = subprocess.Popen([
            sys.executable, str(ROOT / "common" / "qualification_server.py"),
            "--host", "127.0.0.1", "--port", str(server_port),
            "--plan", str(ROOT / "qualification-plan.json"),
            "--ready-timeout-ms", "5000", "--session-timeout-ms", "5000",
            "--final-linger-ms", "100", "--output-dir", str(server_output),
            "--ready-file", str(server_ready),
        ], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        relay = None
        client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        client.settimeout(1.0)
        try:
            wait_ready(server_ready, server)
            relay = subprocess.Popen([
                sys.executable, str(ROOT / "common" / "loss_relay.py"),
                "--listen-host", "127.0.0.1", "--listen-port", str(relay_port),
                "--server-host", "127.0.0.1", "--server-port", str(server_port),
                "--plan", str(ROOT / "qualification-plan.json"),
                "--ready-timeout-ms", "5000", "--session-timeout-ms", "5000",
                "--final-linger-ms", "120", "--output-dir", str(relay_output),
                "--ready-file", str(relay_ready),
            ], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
               universal_newlines=True)
            wait_ready(relay_ready, relay)
            target = ("127.0.0.1", relay_port)
            start = {
                "protocol": PROTOCOL, "version": VERSION,
                "type": "QUAL_TRIAL_START", "studyRunId": run_id,
                "trialId": trial["trialId"], "probeId": probe_id,
                "planSha256": plan["planSha256"],
                "scenario": trial["scenario"], "repetition": trial["repetition"],
                "controlAttempt": 1,
            }
            client.sendto(wire(start), target)
            if receive(client).get("accepted") is not True:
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
                client.sendto(wire(request), target)
                if receive(client).get("sequence") != sequence:
                    raise RuntimeError("bad response")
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
            client.sendto(wire(finish), target)
            rejected = receive(client)
            if rejected.get("accepted") is not False:
                raise RuntimeError("finish unexpectedly accepted")
            abort = {
                "protocol": PROTOCOL, "version": VERSION,
                "type": "QUAL_MATRIX_ABORT", "studyRunId": run_id,
                "planSha256": plan["planSha256"],
                "trialId": trial["trialId"], "probeId": probe_id,
                "failureClass": "INSTRUMENT_FIDELITY_INVALID_CONFIRMATORY_RUN",
                "reasonCodes": rejected["reasonCodes"],
                "counts": rejected["counts"],
                "diffDigest": rejected["diffDigest"], "controlAttempt": 1,
            }
            client.sendto(wire(abort), target)
            abort_ack = receive(client)
            if not (abort_ack.get("accepted") is True and
                    abort_ack.get("aborted") is True):
                raise RuntimeError("abort not acknowledged")
            server_log, _ = server.communicate(timeout=3)
            relay_log, _ = relay.communicate(timeout=3)
            if server.returncode != 1 or relay.returncode != 1:
                raise RuntimeError("server=%d relay=%d\n%s\n%s" %
                                   (server.returncode, relay.returncode,
                                    server_log, relay_log))
            relay_summary = json.loads((relay_output / "relay-summary.json").read_text(
                encoding="utf-8"))
            if not (relay_summary.get("abortSeen") and
                    relay_summary.get("abortAckSeen")):
                raise RuntimeError("relay did not preserve abort evidence")
            print(json.dumps({
                "abortAckSeen": True,
                "relayExit": relay.returncode,
                "serverExit": server.returncode,
                "valid": False,
            }, sort_keys=True))
            return 0
        finally:
            client.close()
            for process in (relay, server):
                if process is not None and process.poll() is None:
                    process.terminate()
                    process.wait(timeout=2)


if __name__ == "__main__":
    sys.exit(main())
