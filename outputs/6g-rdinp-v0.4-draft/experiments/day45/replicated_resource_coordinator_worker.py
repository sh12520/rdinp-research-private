"""Crashable coordinator: replicated signed decision proof followed by two-resource delivery."""
from __future__ import annotations

import argparse
import copy
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "experiments" / "day30"))
sys.path.insert(0, str(ROOT / "reference"))

from distributed_bundle_commit import certificate_digest  # noqa: E402
from rpc_process_cluster import RpcDecisionLogClient, RpcFailure  # noqa: E402


class ResourceRpcError(RuntimeError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def resource_request(url, payload=None):
    try:
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=3) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = json.loads(exc.read().decode("utf-8"))
        raise ResourceRpcError(body.get("error", {}).get("code", "RESOURCE_RPC_ERROR")) from exc
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as exc:
        raise ResourceRpcError("RESOURCE_AGENT_UNAVAILABLE") from exc


def make_certificate(case, decision, reason):
    value = {
        "protocol": "6G-RDINP", "version": "0.4-draft",
        "messageType": "BUNDLE_DECISION_CERTIFICATE",
        "transactionId": case["transactionId"],
        "decisionId": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{case['transactionId']}:{decision}:{reason}")),
        "bundleDigest": case["bundleDigest"],
        "participantSetDigest": case["participantSetDigest"],
        "decision": decision, "reasonCode": reason,
        "decisionByMs": case["decisionByMs"],
    }
    value["certificateDigest"] = certificate_digest(value)
    return value


def prepare_message(case, participant):
    return {
        "messageId": f"{case['transactionId']}-prepare-{participant}",
        "messageType": "PREPARE_RESOURCE", "transactionId": case["transactionId"],
        "bundleDigest": case["bundleDigest"], "participantSetDigest": case["participantSetDigest"],
        "amount": case["amounts"][participant], "capacity": case["capacities"][participant],
    }


def decision_message(case, participant, certificate, proof, crash=False):
    return {
        "messageId": f"{case['transactionId']}-decision-{participant}-{proof['ballot']}",
        "messageType": "APPLY_QUORUM_DECISION", "transactionId": case["transactionId"],
        "certificate": certificate, "quorumProof": proof, "crashAfterPersist": crash,
    }


def invalid_proof(valid, mode):
    proof = copy.deepcopy(valid)
    if mode == "DUPLICATE_RECEIPT":
        proof["acceptReceipts"] = [proof["acceptReceipts"][0], proof["acceptReceipts"][0]]
    elif mode == "TAMPER_SIGNATURE":
        value = proof["acceptReceipts"][0]["signature"]["value"]
        parts = value.split(".")
        index = len(parts[2]) // 2
        parts[2] = parts[2][:index] + ("A" if parts[2][index] != "A" else "B") + parts[2][index + 1:]
        proof["acceptReceipts"][0]["signature"]["value"] = ".".join(parts)
    return proof


def write_result(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--replica-config", type=Path, required=True)
    parser.add_argument("--resource-config", type=Path, required=True)
    parser.add_argument("--members", type=Path, required=True)
    parser.add_argument("--case", type=Path, required=True)
    parser.add_argument("--mode", choices=["NORMAL", "RECOVER"], required=True)
    parser.add_argument("--rank", type=int, required=True)
    parser.add_argument("--crash-after", choices=["NONE", "ACCEPT_1", "ACCEPT_2"], default="NONE")
    parser.add_argument("--pause-after-proof-until", type=Path)
    parser.add_argument("--proof-ready", type=Path)
    parser.add_argument("--result", type=Path, required=True)
    args = parser.parse_args()

    replica_config = json.loads(args.replica_config.read_text(encoding="utf-8"))
    resource_endpoints = json.loads(args.resource_config.read_text(encoding="utf-8"))["endpoints"]
    members = json.loads(args.members.read_text(encoding="utf-8"))
    case = json.loads(args.case.read_text(encoding="utf-8"))
    client = RpcDecisionLogClient(replica_config["endpoints"], replica_config["online"])
    started = time.perf_counter_ns()
    invalid_rejected = False
    try:
        # Promise quorum is an admission gate and therefore precedes any resource PREPARE.
        lease = client.begin_epoch(case["transactionId"], args.rank)
        if args.mode == "NORMAL":
            votes = []
            for participant in sorted(resource_endpoints):
                response = resource_request(resource_endpoints[participant] + "/event", prepare_message(case, participant))
                votes.append(response["vote"])
            requested = make_certificate(
                case,
                "COMMIT" if all(vote == "PREPARED" for vote in votes) else "ABORT",
                "ALL_RESOURCES_PREPARED" if all(vote == "PREPARED" for vote in votes) else "RESOURCE_REJECTED",
            )
        else:
            requested = make_certificate(case, "ABORT", "RECOVERY_ABORT_IF_UNCHOSEN")

        candidate = client.select_candidate(lease, requested)
        accepted_by = []
        receipts = []
        for replica_id in sorted(replica_config["online"]):
            try:
                receipt = client.accept_one(replica_id, lease, candidate)
                accepted_by.append(replica_id)
                receipts.append(receipt)
                if args.crash_after == f"ACCEPT_{len(accepted_by)}":
                    os._exit(77)
                if len(accepted_by) == 2:
                    break
            except RpcFailure as exc:
                if exc.code not in {"REPLICA_UNAVAILABLE", "COORDINATOR_EPOCH_FENCED"}:
                    raise
        if len(accepted_by) < 2:
            raise RuntimeError("DECISION_LOG_QUORUM_UNAVAILABLE")

        for replica_id in sorted(replica_config["online"]):
            try:
                client.learn_one(replica_id, case["transactionId"], candidate, receipts)
            except RpcFailure as exc:
                if exc.code != "REPLICA_UNAVAILABLE":
                    raise
        proof = {
            "messageType": "REPLICA_QUORUM_PROOF",
            "replicaSetDigest": members["replicaSetDigest"],
            "ballot": lease.ballot, "quorumSize": 2,
            "acceptedBy": accepted_by, "acceptReceipts": receipts,
        }
        if args.proof_ready:
            args.proof_ready.write_text(json.dumps({"acceptedBy": accepted_by}), encoding="utf-8")
        if args.pause_after_proof_until:
            deadline = time.monotonic() + 15
            while not args.pause_after_proof_until.exists():
                if time.monotonic() > deadline:
                    raise TimeoutError("proof delivery pause timed out")
                time.sleep(0.02)

        mode = case.get("invalidProofMode")
        if mode:
            bad = decision_message(case, "radio.tx", candidate, invalid_proof(proof, mode))
            bad["messageId"] += "-invalid"
            try:
                resource_request(resource_endpoints["radio.tx"] + "/event", bad)
            except ResourceRpcError as exc:
                invalid_rejected = exc.code == "QUORUM_PROOF_INVALID"
            if not invalid_rejected:
                raise RuntimeError("INVALID_PROOF_WAS_NOT_REJECTED")

        states = []
        for participant in sorted(resource_endpoints):
            response = resource_request(
                resource_endpoints[participant] + "/event",
                decision_message(case, participant, candidate, proof,
                                 case.get("crashDecisionParticipant") == participant and args.mode == "NORMAL"),
            )
            states.append(response["state"])
        write_result(args.result, {
            "status": "DONE", "decision": candidate["decision"], "certificate": candidate,
            "quorumProof": proof, "states": states, "invalidProofRejected": invalid_rejected,
            "elapsedMs": (time.perf_counter_ns() - started) / 1_000_000,
        })
    except Exception as exc:
        write_result(args.result, {
            "status": "ERROR", "errorCode": getattr(exc, "code", type(exc).__name__),
            "detail": str(exc), "elapsedMs": (time.perf_counter_ns() - started) / 1_000_000,
        })
        raise SystemExit(2)


if __name__ == "__main__":
    main()
