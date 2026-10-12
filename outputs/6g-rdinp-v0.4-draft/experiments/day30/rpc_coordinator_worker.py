"""Separate coordinator/recovery process with deterministic crash markers."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from rpc_process_cluster import RpcDecisionLogClient, RpcFailure


def write_marker(directory: Path, name: str, value: dict) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{name}.json").write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--certificate", type=Path, required=True)
    parser.add_argument("--transaction-id", required=True)
    parser.add_argument("--coordinator-rank", type=int, required=True)
    parser.add_argument("--markers", type=Path, required=True)
    parser.add_argument("--result", type=Path, required=True)
    parser.add_argument("--crash-after", choices=["NONE", "PROMISE", "ACCEPT_1", "ACCEPT_2", "LEARN_1"], default="NONE")
    parser.add_argument("--pause-after-promise-until", type=Path)
    args = parser.parse_args()

    config = json.loads(args.config.read_text(encoding="utf-8"))
    requested = json.loads(args.certificate.read_text(encoding="utf-8"))
    client = RpcDecisionLogClient(config["endpoints"], config["online"])
    started = time.perf_counter_ns()
    try:
        lease = client.begin_epoch(args.transaction_id, args.coordinator_rank)
        write_marker(args.markers, "promise", {"ballot": lease.ballot, "promisedBy": lease.promised_by})
        if args.pause_after_promise_until:
            while not args.pause_after_promise_until.exists():
                time.sleep(0.01)
        if args.crash_after == "PROMISE":
            os._exit(71)

        candidate = client.select_candidate(lease, requested)
        accepted_by = []
        accept_receipts = []
        for replica_id in sorted(config["online"]):
            try:
                receipt = client.accept_one(replica_id, lease, candidate)
                accepted_by.append(replica_id)
                accept_receipts.append(receipt)
                write_marker(args.markers, f"accept-{len(accepted_by)}", {"replicaId": replica_id, "ballot": lease.ballot})
                if args.crash_after == f"ACCEPT_{len(accepted_by)}":
                    os._exit(72 + len(accepted_by))
            except RpcFailure as exc:
                if exc.code not in {"REPLICA_UNAVAILABLE", "COORDINATOR_EPOCH_FENCED"}:
                    raise
        if len(accepted_by) < 2:
            raise RpcFailure("COORDINATOR_EPOCH_FENCED", "accept quorum not obtained")

        learned_by = []
        for replica_id in sorted(config["online"]):
            try:
                client.learn_one(replica_id, args.transaction_id, candidate, accept_receipts)
                learned_by.append(replica_id)
                write_marker(args.markers, f"learn-{len(learned_by)}", {"replicaId": replica_id})
                if args.crash_after == f"LEARN_{len(learned_by)}":
                    os._exit(76 + len(learned_by))
            except RpcFailure as exc:
                if exc.code != "REPLICA_UNAVAILABLE":
                    raise
        result = {
            "status": "CHOSEN", "ballot": lease.ballot,
            "decision": candidate["decision"], "decisionId": candidate["decisionId"],
            "certificateDigest": candidate["certificateDigest"],
            "acceptedBy": accepted_by, "learnedBy": learned_by,
            "elapsedMs": (time.perf_counter_ns() - started) / 1_000_000,
        }
        args.result.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as exc:
        args.result.write_text(json.dumps({
            "status": "ERROR", "errorCode": getattr(exc, "code", type(exc).__name__),
            "detail": str(exc), "elapsedMs": (time.perf_counter_ns() - started) / 1_000_000,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        raise


if __name__ == "__main__":
    main()
