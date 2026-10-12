"""Actual UDP client/server, Python 3.6+, same-host monotonic-clock contract."""
import argparse
import json
import select
import signal
import socket
import threading
import time
from pathlib import Path

from ledger import Ledger, REQUESTED, digest, encode, now_ns
from timing import VERSION, contract


def envelope(trial, operation, body):
    return {"version": VERSION, "trialId": trial, "negotiationId": "neg-" + trial,
            "operation": operation, "requestId": operation + "-" + trial, "body": body}


def serve(sock, database, trial, position, bound, stop, ready=None, events=None):
    events = events if events is not None else []
    ledger = Ledger(database, trial, position, bound)
    sock.settimeout(0.002)
    if ready:
        ready.set()
    try:
        while not stop.is_set():
            ledger.expire()
            try:
                raw, peer = sock.recvfrom(4096)
            except socket.timeout:
                continue
            received = now_ns()
            try:
                if len(raw) > 1400:
                    raise ValueError("oversized datagram")
                message = json.loads(raw.decode("utf-8"))
                response = ledger.handle(message)
                payload = encode(response)
                sock.sendto(payload, peer)
                events.append({"event": "SERVER_EXCHANGE", "atNs": received,
                               "sentAtNs": now_ns(), "request": message, "response": response})
            except (ValueError, KeyError, TypeError) as error:
                events.append({"event": "SERVER_REJECTED_INPUT", "atNs": received, "error": str(error)})
        ledger.expire()
        return {"snapshot": ledger.snapshot(), "audit": ledger.audit(), "events": events}
    finally:
        ledger.close()
        sock.close()


def run_client(trial, bound, server, bind=("127.0.0.1", 0), events=None):
    events = events if events is not None else []
    cfg = contract(bound)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(bind)
    sock.setblocking(False)
    start = now_ns()
    guard = start + cfg["firstResponseGuardMs"] * 1000000
    deadline = start + cfg["terminalDeadlineMs"] * 1000000
    lease = start + cfg["resourceLeaseMs"] * 1000000
    intent = envelope(trial, "INTENT", {"requested": REQUESTED, "startNs": start,
                                      "leaseUntilNs": lease, "deadlineNs": deadline})
    send_jitter = []
    attempts = 0

    def send(message, stage, attempt=None, planned=None):
        before = now_ns()
        if before >= deadline:
            raise TimeoutError("total deadline exceeded before send")
        if planned is not None:
            jitter = max(0, before - planned)
            send_jitter.append(jitter)
            if jitter > cfg["sendJitterMs"] * 1000000:
                raise RuntimeError("LOCAL_SCHEDULER_OVERRUN")
        payload = encode(message)
        if len(payload) > 1400:
            raise ValueError("outgoing datagram exceeds no-fragment budget")
        sock.sendto(payload, server)
        events.append({"event": "CLIENT_SEND", "atNs": before, "stage": stage,
                       "attempt": attempt, "message": message, "bytes": len(payload)})

    def receive(message, limit):
        while now_ns() < limit:
            remaining = max(0, limit - now_ns()) / 1000000000.0
            readable, _, _ = select.select([sock], [], [], remaining)
            if not readable:
                return None
            raw, peer = sock.recvfrom(4096)
            at = now_ns()
            if at > limit:
                return None
            try:
                response = json.loads(raw.decode("utf-8"))
                if peer != server or any(response.get(k) != message[k] for k in
                        ("version", "trialId", "negotiationId", "operation", "requestId")):
                    raise ValueError("response identity mismatch")
                if message["operation"] == "INTENT":
                    body = dict(response)
                    claimed = body.pop("decisionDigest")
                    if digest(body) != claimed:
                        raise ValueError("response digest mismatch")
                    if response.get("status") not in ("RESOURCE_OFFER", "RESOURCE_REJECTED"):
                        raise ValueError("invalid intent response")
                events.append({"event": "CLIENT_RECEIVE", "atNs": at, "response": response})
                return response
            except (ValueError, KeyError, AttributeError) as error:
                events.append({"event": "CLIENT_INVALID_RESPONSE", "atNs": at, "error": str(error)})
        return None

    def clean_exchange(message, stage):
        stage_start = now_ns()
        send(message, stage)
        response = receive(message, min(deadline, stage_start + cfg["cleanExchangeBudgetMs"] * 1000000))
        if response is None:
            raise TimeoutError("post-intent exchange unconfirmed: " + stage)
        return response

    status = None
    reason = None
    decision_digest = None
    try:
        first = None
        for attempt in range(1, cfg["maxAttempts"] + 1):
            planned = start + (attempt - 1) * cfg["retryMs"] * 1000000
            delay = max(0, planned - now_ns()) / 1000000000.0
            if delay:
                time.sleep(delay)
            send(intent, "INTENT", attempt, planned)
            attempts += 1
            next_send = start + attempt * cfg["retryMs"] * 1000000
            limit = guard if attempt == cfg["maxAttempts"] else min(guard, next_send)
            first = receive(intent, limit)
            if first is not None:
                break
        if first is None:
            status = "ASSUMPTION_BOUND_EXCEEDED"
            reason = "NO_CONFIRMED_INTENT_RESPONSE"
            if now_ns() > guard + cfg["guardJitterMs"] * 1000000:
                raise RuntimeError("LOCAL_SCHEDULER_OVERRUN")
        else:
            second = clean_exchange(intent, "INTENT_REPLAY")
            if second != first:
                raise ValueError("intent replay changed response")
            if first["status"] == "RESOURCE_REJECTED":
                status, reason = first["status"], first["reason"]
                decision_digest = first["decisionDigest"]
            else:
                commit = envelope(trial, "COMMIT", {k: first[k] for k in
                                  ("reservationId", "epoch", "fencingToken", "decisionDigest")})
                receipt = clean_exchange(commit, "COMMIT")
                if (receipt.get("status") != "RESOURCE_COMMITTED"
                        or receipt.get("decisionDigest") != first["decisionDigest"]
                        or receipt.get("reservationId") != first["reservationId"]
                        or receipt.get("epoch") != 1 or receipt.get("currentEpoch") != 2):
                    raise ValueError("commit receipt binding mismatch")
                repeated = clean_exchange(commit, "COMMIT_REPLAY")
                if receipt != repeated:
                    raise ValueError("commit replay changed receipt")
                status, reason = receipt["status"], receipt["reason"]
                decision_digest = receipt["decisionDigest"]
    except (RuntimeError, TimeoutError, ValueError) as error:
        # Never claim resource rejection after a COMMIT may have taken effect.
        status, reason = "UNCONFIRMED_OR_LOCAL_FAILURE", str(error)
    finally:
        sock.close()
    terminal = now_ns()
    return {"trialId": trial, "status": status, "reason": reason,
            "decisionDigest": decision_digest, "startNs": start, "terminalAtNs": terminal,
            "deadlineNs": deadline, "leaseUntilNs": lease, "intentAttempts": attempts,
            "maxSendJitterNs": max(send_jitter or [0]),
            "deadlineMet": terminal <= deadline, "events": events}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("server", "client"))
    parser.add_argument("--trial", required=True)
    parser.add_argument("--bound", type=int, required=True)
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, default=49360)
    parser.add_argument("--bind", default="0.0.0.0")
    parser.add_argument("--client-port", type=int, default=0)
    parser.add_argument("--position", choices=("BEFORE_RESERVE", "AFTER_RESERVE"))
    parser.add_argument("--database")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise SystemExit("refusing to overwrite output")
    # Reserve the result path before opening sockets, so permission failures are early.
    with output.open("x", encoding="utf-8") as stream:
        if args.mode == "client":
            result = run_client(args.trial, args.bound, (args.host, args.port), (args.bind, args.client_port))
        else:
            if not args.database or not args.position:
                raise SystemExit("server requires database and position")
            stop = threading.Event()
            signal.signal(signal.SIGTERM, lambda *_: stop.set())
            signal.signal(signal.SIGINT, lambda *_: stop.set())
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.bind((args.host, args.port))

            class Ready(object):
                def set(self):
                    print(json.dumps({"event": "SERVER_READY", "trialId": args.trial}), flush=True)

            result = serve(sock, args.database, args.trial, args.position, args.bound, stop, Ready())
        json.dump(result, stream, sort_keys=True, indent=2)
        stream.write("\n")
    if args.mode == "client" and (not result["deadlineMet"] or result["status"] == "UNCONFIRMED_OR_LOCAL_FAILURE"):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
