"""72 real UDP loopback trials with an independent initial-burst relay.

No PCAP is claimed. Relay packet events are compared with the expected Linux
router record weights (dropped=1, forwarded=2) as a separate wire-shape check.
"""
import argparse
import hashlib
import heapq
import json
import select
import socket
import threading
import time
from collections import Counter
from pathlib import Path

from ledger import REQUESTED, ZERO, now_ns
from timing import contract, counterexamples
from udp_runtime import run_client, serve


class Relay(threading.Thread):
    def __init__(self, server, direction, drop_count):
        super(Relay, self).__init__()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.address = self.sock.getsockname()
        self.server = server
        self.direction = direction
        self.remaining = drop_count
        self.stop = threading.Event()
        self.events = []
        self.pending = []
        self.client = None
        self.error = None

    def run(self):
        serial = 0
        try:
            while not self.stop.is_set() or self.pending:
                now = now_ns()
                while self.pending and self.pending[0][0] <= now:
                    _, _, raw, destination = heapq.heappop(self.pending)
                    self.sock.sendto(raw, destination)
                if self.stop.is_set() and not self.pending:
                    break
                ready, _, _ = select.select([self.sock], [], [], 0.001)
                if not ready:
                    continue
                raw, peer = self.sock.recvfrom(4096)
                direction = "RESPONSE" if peer == self.server else "REQUEST"
                if direction == "REQUEST":
                    self.client = peer
                destination = self.client if direction == "RESPONSE" else self.server
                dropped = direction == self.direction and self.remaining > 0
                if dropped:
                    self.remaining -= 1
                self.events.append({"direction": direction, "dropped": dropped,
                                    "atNs": now_ns(), "bytes": len(raw),
                                    "payload": json.loads(raw.decode())})
                if not dropped:
                    serial += 1
                    heapq.heappush(self.pending, (now_ns() + 5000000, serial, raw, destination))
        except Exception as error:
            self.error = repr(error)
        finally:
            self.sock.close()


def check(plan, client, server, relay):
    errors = []
    def require(ok, label):
        if not ok:
            errors.append(label)

    cfg = contract(plan["B"])
    snap = server["snapshot"]
    effect = plan["expectedResourceEffect"]
    expected_counts = {
        "NONE": (0, 0, 0), "REJECT_ONCE": (1, 0, 0),
        "RESERVE_COMMIT_ONCE": (1, 1, 0), "RESERVE_EXPIRE_ONCE": (1, 0, 1),
    }[effect]
    require(client["status"] == plan["expectedOutcome"], "client-semantic-outcome")
    expected_reason = "NO_CONFIRMED_INTENT_RESPONSE" if plan["contractCase"] == "B_PLUS_ONE" else plan["expectedReason"]
    require(client["reason"] == expected_reason, "client-semantic-reason")
    require(client["deadlineMet"], "client-deadline")
    require(client["intentAttempts"] == plan["maxAttempts"], "intent-attempt-count")
    require(snap["tentative"] == ZERO, "orphan-reservation")
    require(snap["committed"] == (REQUESTED if effect == "RESERVE_COMMIT_ONCE" else ZERO), "committed-vector")
    require(tuple(snap[k] for k in ("intentEffects", "commitEffects", "releaseEffects")) == expected_counts, "resource-side-effects")
    require(snap["epochTransitions"] == int(plan["expectedEpochTransition"] == "true"), "epoch-reachability")
    expected_state = {"NONE": "AVAILABLE", "REJECT_ONCE": "REJECTED", "RESERVE_COMMIT_ONCE": "CONFIRMED", "RESERVE_EXPIRE_ONCE": "EXPIRED"}[effect]
    require(snap["state"] == expected_state, "resource-final-state")
    if snap["releaseEffects"]:
        require(snap["releasedAtNs"] <= client["startNs"] + cfg["resourceReleaseDeadlineMs"] * 1000000, "release-deadline")
    if snap["commitEffects"]:
        require(snap["committedAtNs"] < client["leaseUntilNs"], "commit-before-lease")
    if plan["agreementRequired"] == "true":
        require(client["decisionDigest"] == snap["decisionDigest"], "decision-agreement")
    require(not any(e["event"] == "SERVER_REJECTED_INPUT" for e in server["events"]), "server-input-errors")
    require(relay.error is None, "relay-error")
    observed_drops = sum(int(e["dropped"]) for e in relay.events)
    wire_weight = sum(1 if e["dropped"] else 2 for e in relay.events)
    require(observed_drops == plan["dropCount"], "exact-initial-drop-count")
    require(wire_weight == plan["expectedPcapPacketCount"], "relay-wire-weight")
    # Check the complete request/response operation sequence independently of counts.
    n = plan["maxAttempts"]
    delivered_intents = (n - plan["dropCount"]) if plan["lossDirection"] == "REQUEST" else n
    bounded = plan["contractCase"] == "IN_BOUND"
    server_operations = [e["request"]["operation"] for e in server["events"] if e["event"] == "SERVER_EXCHANGE"]
    expected_ops = ["INTENT"] * (delivered_intents + int(bounded))
    if bounded and plan["epochChangePosition"] == "AFTER_RESERVE":
        expected_ops += ["COMMIT", "COMMIT"]
    require(server_operations == expected_ops, "server-operation-sequence")
    for e in relay.events:
        require(e["payload"]["trialId"] == plan["trialId"], "wire-identity")
        require(e["bytes"] <= 1400, "datagram-size")
    return {"trialId": plan["trialId"], "errors": errors, "valid": not errors,
            "clientReason": client["reason"], "relayError": relay.error,
            "relayWireWeight": wire_weight, "observedDrops": observed_drops,
            "status": client["status"], "clientElapsedMs": (client["terminalAtNs"] - client["startNs"]) / 1000000.0,
            "deadlineMs": cfg["terminalDeadlineMs"], "maxSendJitterNs": client["maxSendJitterNs"]}


def run_trial(plan, directory):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    stop = threading.Event()
    ready = threading.Event()
    outcome = {}
    def server_main():
        try:
            outcome["result"] = serve(sock, directory / "ledger.sqlite", plan["trialId"],
                                      plan["epochChangePosition"], plan["B"], stop, ready)
        except Exception as error:
            outcome["error"] = repr(error)
            ready.set()
    server_thread = threading.Thread(target=server_main)
    relay = Relay(sock.getsockname(), plan["lossDirection"], plan["dropCount"])
    server_thread.start()
    relay.start()
    try:
        if not ready.wait(5) or "error" in outcome:
            raise RuntimeError("server readiness failed: " + str(outcome))
        client = run_client(plan["trialId"], plan["B"], relay.address)
        # Observation extends through the lease deadline; this does not change
        # the client's measured terminal timestamp or resource expiry timestamp.
        observe_until = client["startNs"] + (contract(plan["B"])["resourceReleaseDeadlineMs"] + 30) * 1000000
        delay = (observe_until - now_ns()) / 1000000000.0
        if delay > 0:
            time.sleep(delay)
    finally:
        relay.stop.set()
        relay.join(3)
        stop.set()
        server_thread.join(3)
    if server_thread.is_alive() or relay.is_alive() or "error" in outcome:
        raise RuntimeError("runtime did not exit cleanly: " + str(outcome))
    server = outcome["result"]
    record = check(plan, client, server, relay)
    for name, data in (("client.json", client), ("server.json", server),
                       ("relay.json", relay.events), ("validation.json", record)):
        with (directory / name).open("x", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2, sort_keys=True)
            stream.write("\n")
    return record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(exist_ok=False, parents=True)
    root = Path(__file__).resolve().parent
    plan_path = root / "candidate-plan.json"
    document = json.loads(plan_path.read_text(encoding="utf-8"))
    original_hash = hashlib.sha256((root.parent / "matrix-plan.json").read_bytes()).hexdigest()
    if original_hash != document["originalMatrixSha256"]:
        raise SystemExit("original matrix identity mismatch")
    plans = document["rows"]
    for plan in plans:
        if plan["timingV2"] != contract(plan["B"]):
            raise SystemExit("candidate plan/runtime timing mismatch")
    sources = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in root.glob("*.py")}
    with (args.output / "run-context.json").open("x", encoding="utf-8") as stream:
        json.dump({"sourceSha256": sources, "candidatePlanSha256": hashlib.sha256(plan_path.read_bytes()).hexdigest(),
                   "originalMatrixSha256": original_hash}, stream, indent=2, sort_keys=True)
    records = []
    for plan in plans:
        directory = args.output / plan["trialId"]
        directory.mkdir()
        record = run_trial(plan, directory)
        records.append(record)
        print(json.dumps(record, sort_keys=True), flush=True)
    summary = {
        "kind": "REAL_UDP_LOOPBACK_WITH_USERSPACE_RELAY",
        "kernelExperimentRuns": 0,
        "trials": len(records), "validTrials": sum(int(r["valid"]) for r in records),
        "relayWireWeightTotal": sum(r["relayWireWeight"] for r in records),
        "pcapCaptured": None,
        "terminalDistribution": dict(Counter(r["status"] for r in records)),
        "oldTimingCounterexamples": counterexamples(),
        "maxClientElapsedMs": max(r["clientElapsedMs"] for r in records),
        "maxSendJitterNs": max(r["maxSendJitterNs"] for r in records),
        "invalidTrials": [r for r in records if not r["valid"]],
    }
    summary["valid"] = len(records) == 72 and summary["validTrials"] == 72 and summary["relayWireWeightTotal"] == 648
    with (args.output / "summary.json").open("x", encoding="utf-8") as stream:
        json.dump(summary, stream, indent=2, sort_keys=True)
        stream.write("\n")
    print(json.dumps(summary, sort_keys=True))
    return 0 if summary["valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
