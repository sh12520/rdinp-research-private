"""Process harness and RPC client for the Day30 decision-log experiment."""

from __future__ import annotations

import copy
import hashlib
import json
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, Optional


HERE = Path(__file__).resolve().parent
REFERENCE = HERE.parent.parent / "reference"
sys.path.insert(0, str(REFERENCE))

from distributed_bundle_commit import canonical, certificate_digest  # noqa: E402
from profile_lifecycle import LifecycleError  # noqa: E402


QUORUM = 2
BALLOT_STRIDE = 65536
SECURITY = HERE.parent.parent / "security"
ACCEPT_RECEIPT_CLI = SECURITY / "accept_receipt_cli.js"


def receipt_crypto(payload: dict) -> dict:
    completed = subprocess.run(
        ["node", str(ACCEPT_RECEIPT_CLI)],
        input=json.dumps(payload, ensure_ascii=False), text=True,
        capture_output=True, timeout=10, check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"accept receipt crypto failed: {completed.stderr.strip()}")
    return json.loads(completed.stdout)


@dataclass(frozen=True)
class RpcLease:
    transaction_id: str
    ballot: int
    coordinator_rank: int
    promised_by: tuple[str, ...]
    inherited: Optional[dict]


class RpcFailure(RuntimeError):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def request_json(url: str, *, payload: Optional[dict] = None, timeout: float = 2.0) -> dict:
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = json.loads(exc.read().decode("utf-8"))
        error = body.get("error", {})
        raise RpcFailure(error.get("code", "RPC_HTTP_ERROR"), error.get("detail", "")) from exc
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as exc:
        raise RpcFailure("REPLICA_UNAVAILABLE", str(exc)) from exc


class RpcDecisionLogClient:
    def __init__(self, endpoints: Dict[str, str], online: Optional[Iterable[str]] = None):
        self.endpoints = dict(endpoints)
        self.online = set(online if online is not None else endpoints)

    def set_online(self, replica_ids: Iterable[str]) -> None:
        self.online = set(replica_ids)

    def _reachable(self) -> list[str]:
        if len(self.online) < QUORUM:
            raise LifecycleError("DECISION_LOG_QUORUM_UNAVAILABLE", "fewer than two configured replica endpoints")
        return sorted(self.online)

    def get(self, replica_id: str, path: str, transaction_id: str) -> dict:
        query = urllib.parse.urlencode({"transactionId": transaction_id})
        return request_json(f"{self.endpoints[replica_id]}{path}?{query}")

    def post(self, replica_id: str, path: str, payload: dict) -> dict:
        return request_json(f"{self.endpoints[replica_id]}{path}", payload=payload)

    def begin_epoch(self, transaction_id: str, coordinator_rank: int) -> RpcLease:
        if not 1 <= coordinator_rank < BALLOT_STRIDE:
            raise ValueError("coordinator_rank must be in [1,65535]")
        reachable = self._reachable()
        ballots = []
        live = []
        for replica_id in reachable:
            try:
                ballots.append(int(self.get(replica_id, "/max-ballot", transaction_id)["ballot"]))
                live.append(replica_id)
            except RpcFailure as exc:
                if exc.code != "REPLICA_UNAVAILABLE":
                    raise
        if len(live) < QUORUM:
            raise LifecycleError("DECISION_LOG_QUORUM_UNAVAILABLE", "fewer than two replicas responded")
        ballot = ((max(ballots) // BALLOT_STRIDE) + 1) * BALLOT_STRIDE + coordinator_rank
        promised, accepted = [], []
        for replica_id in live:
            try:
                response = self.post(replica_id, "/promise", {"transactionId": transaction_id, "ballot": ballot})
                promised.append(replica_id)
                if response.get("accepted"):
                    accepted.append(response["accepted"])
            except RpcFailure as exc:
                if exc.code not in {"REPLICA_UNAVAILABLE", "COORDINATOR_EPOCH_FENCED"}:
                    raise
        if len(promised) < QUORUM:
            raise LifecycleError("COORDINATOR_EPOCH_FENCED", "ballot failed to obtain promise quorum")
        inherited = None
        if accepted:
            highest = max(item["ballot"] for item in accepted)
            candidates = {item["certificate"]["certificateDigest"]: item["certificate"]
                          for item in accepted if item["ballot"] == highest}
            if len(candidates) != 1:
                raise LifecycleError("DISTRIBUTED_DECISION_CONFLICT", "conflicting highest accepted values")
            inherited = next(iter(candidates.values()))
        return RpcLease(transaction_id, ballot, coordinator_rank, tuple(promised), inherited)

    @staticmethod
    def select_candidate(lease: RpcLease, requested: dict) -> dict:
        candidate = copy.deepcopy(lease.inherited or requested)
        if candidate.get("transactionId") != lease.transaction_id:
            raise LifecycleError("DISTRIBUTED_DECISION_CONFLICT", "candidate transaction mismatch")
        if candidate.get("certificateDigest") != certificate_digest(candidate):
            raise LifecycleError("DECISION_CERTIFICATE_INVALID", "candidate digest mismatch")
        return candidate

    def accept_one(self, replica_id: str, lease: RpcLease, certificate: dict) -> dict:
        response = self.post(replica_id, "/accept", {
            "transactionId": lease.transaction_id, "ballot": lease.ballot,
            "certificate": certificate,
        })
        return response["receipt"]

    def learn_one(self, replica_id: str, transaction_id: str, certificate: dict, accept_receipts: Iterable[dict]) -> None:
        receipts = list(accept_receipts)
        self.post(replica_id, "/learn", {
            "transactionId": transaction_id, "certificate": certificate,
            "acceptedBy": sorted({item["replicaId"] for item in receipts}),
            "acceptReceipts": receipts,
        })

    def read_learned(self, replica_id: str, transaction_id: str) -> Optional[dict]:
        return self.get(replica_id, "/learned", transaction_id)["certificate"]

    def read_learned_record(self, replica_id: str, transaction_id: str) -> dict:
        return self.get(replica_id, "/learned", transaction_id)

    def read_accepted(self, replica_id: str, transaction_id: str) -> Optional[dict]:
        return self.get(replica_id, "/accepted", transaction_id)["accepted"]

    def inspect_safety(self, transaction_id: str, replica_ids: Optional[Iterable[str]] = None) -> dict:
        ids = sorted(replica_ids if replica_ids is not None else self.endpoints)
        accepted, learned = [], []
        for replica_id in ids:
            try:
                value = self.read_accepted(replica_id, transaction_id)
                if value:
                    accepted.append((replica_id, value))
                value = self.read_learned(replica_id, transaction_id)
                if value:
                    learned.append((replica_id, value))
            except RpcFailure as exc:
                if exc.code != "REPLICA_UNAVAILABLE":
                    raise
        groups: Dict[str, list[str]] = {}
        for replica_id, value in accepted:
            groups.setdefault(value["certificate"]["certificateDigest"], []).append(replica_id)
        learned_digests = {value["certificateDigest"] for _, value in learned}
        chosen_digests = {key for key, voters in groups.items() if len(voters) >= QUORUM} | learned_digests
        return {
            "accepted": accepted, "learned": learned,
            "chosenDigests": sorted(chosen_digests),
            "singleDecision": len(chosen_digests) <= 1,
        }


class ReplicaProcessHarness:
    def __init__(self, directory: str | Path):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.ports = {name: self._free_port() for name in ("r1", "r2", "r3")}
        self.endpoints = {name: f"http://127.0.0.1:{port}" for name, port in self.ports.items()}
        ordered_ids = sorted(self.endpoints)
        self.replica_set_digest = hashlib.sha256(canonical(ordered_ids)).hexdigest()
        self.key_paths = {}
        members = {}
        for replica_id in ordered_ids:
            private_path = self.directory / f"{replica_id}.accept-private.pem"
            public_path = self.directory / f"{replica_id}.accept-public.pem"
            receipt_crypto({"op": "generate", "privateKeyPath": str(private_path), "publicKeyPath": str(public_path)})
            kid = f"did:example:{replica_id}#accept-es256"
            self.key_paths[replica_id] = {"private": private_path, "public": public_path, "kid": kid}
            members[replica_id] = {
                "endpoint": self.endpoints[replica_id], "kid": kid,
                "publicKeyPath": str(public_path),
            }
        self.members_path = self.directory / "members.json"
        self.members_path.write_text(json.dumps({
            "replicaSetDigest": self.replica_set_digest, "members": members,
        }, indent=2), encoding="utf-8")
        self.processes: Dict[str, subprocess.Popen] = {}
        self.handles: Dict[str, tuple] = {}

    @staticmethod
    def _free_port() -> int:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            return int(sock.getsockname()[1])

    def start_node(self, replica_id: str) -> None:
        if replica_id in self.processes and self.processes[replica_id].poll() is None:
            return
        ready = self.directory / f"{replica_id}.ready"
        if ready.exists():
            ready.unlink()
        stdout = (self.directory / f"{replica_id}.stdout.log").open("ab")
        stderr = (self.directory / f"{replica_id}.stderr.log").open("ab")
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        process = subprocess.Popen([
            sys.executable, str(HERE / "rpc_replica_server.py"),
            "--replica-id", replica_id, "--db", str(self.directory / f"{replica_id}.sqlite"),
            "--port", str(self.ports[replica_id]), "--ready", str(ready),
            "--members", str(self.members_path),
            "--private-key", str(self.key_paths[replica_id]["private"]),
            "--kid", self.key_paths[replica_id]["kid"],
        ], stdout=stdout, stderr=stderr, creationflags=flags)
        self.processes[replica_id] = process
        self.handles[replica_id] = (stdout, stderr)
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f"replica {replica_id} exited during startup")
            if ready.exists():
                try:
                    request_json(f"{self.endpoints[replica_id]}/health", timeout=0.2)
                    return
                except RpcFailure:
                    pass
            time.sleep(0.03)
        raise TimeoutError(f"replica {replica_id} did not become ready")

    def start_all(self) -> None:
        for replica_id in sorted(self.endpoints):
            self.start_node(replica_id)

    def stop_node(self, replica_id: str) -> None:
        process = self.processes.get(replica_id)
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
        handles = self.handles.pop(replica_id, ())
        for handle in handles:
            handle.close()

    def close(self) -> None:
        for replica_id in list(self.processes):
            self.stop_node(replica_id)

    def write_config(self, path: Path, online: Optional[Iterable[str]] = None) -> None:
        path.write_text(json.dumps({
            "endpoints": self.endpoints,
            "online": sorted(online if online is not None else self.endpoints),
        }, indent=2), encoding="utf-8")
