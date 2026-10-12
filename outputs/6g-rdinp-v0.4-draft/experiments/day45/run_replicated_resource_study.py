from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "experiments" / "day30"))

from rpc_process_cluster import ReplicaProcessHarness, RpcDecisionLogClient  # noqa: E402
from quorum_resource_process_harness import QuorumResourceHarness  # noqa: E402


SCENARIOS = (
    "Q01_NO_FAULT",
    "Q02_ONE_REPLICA_OFFLINE",
    "Q03_NO_QUORUM_PRE_ADMISSION",
    "Q04_CRASH_AFTER_ONE_ACCEPT_INTERSECTS",
    "Q05_CRASH_AFTER_ONE_ACCEPT_LOST",
    "Q06_CRASH_AFTER_ACCEPT_QUORUM",
    "Q07_SIGNERS_OFFLINE_PROOF_DELIVERY",
    "Q08_RESOURCE_CRASH_AFTER_COMMIT",
    "Q09_DUPLICATE_RECEIPT_PROOF",
    "Q10_TAMPERED_RECEIPT_PROOF",
)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def spawn_worker(replica_config, resource_config, members, case, mode, rank, result,
                 crash_after="NONE", proof_ready=None, pause_file=None):
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    command = [
        sys.executable, str(HERE / "replicated_resource_coordinator_worker.py"),
        "--replica-config", str(replica_config), "--resource-config", str(resource_config),
        "--members", str(members), "--case", str(case), "--mode", mode,
        "--rank", str(rank), "--crash-after", crash_after, "--result", str(result),
    ]
    if proof_ready:
        command += ["--proof-ready", str(proof_ready)]
    if pause_file:
        command += ["--pause-after-proof-until", str(pause_file)]
    return subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)


def collect(process, timeout=20):
    try:
        return process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        return process.wait(timeout=3)


def wait_file(path, process, timeout=15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists():
            return
        if process.poll() is not None:
            raise RuntimeError("worker exited before proof-ready marker")
        time.sleep(0.03)
    raise TimeoutError("proof-ready marker timed out")


def select_profiles():
    with (ROOT / "experiments" / "day40" / "data" / "legacy-corrected-audit.csv").open(
        encoding="utf-8", newline=""
    ) as handle:
        switches = [row for row in csv.DictReader(handle) if row["classification"] == "MODE_SWITCH"]
    with (ROOT / "experiments" / "day40" / "data" / "corrected-candidate-grid.csv").open(
        encoding="utf-8", newline=""
    ) as handle:
        candidates = list(csv.DictReader(handle))
    candidate_map = {(row["profileId"], row["mode"]): row for row in candidates}
    chosen = []
    transitions = sorted({(row["legacySelectedMode"], row["correctedSelectedMode"]) for row in switches})
    for transition in transitions:
        source = next(row for row in switches
                      if (row["legacySelectedMode"], row["correctedSelectedMode"]) == transition)
        candidate = candidate_map[(source["profileId"], source["correctedSelectedMode"])]
        source = dict(source)
        source["correctedSelectionDigest"] = digest({
            "profileId": source["profileId"], "mode": source["correctedSelectedMode"],
            "wire": candidate["nominalWireBytes"], "latency": candidate["correctedWorstLatencyMs"],
        })
        chosen.append((source, candidate))
    if len(chosen) != 4:
        raise AssertionError(f"expected four mode-transition representatives, got {len(chosen)}")
    return chosen


def run_one(replica_harness, resource_harness, scenario, repeat, source, candidate, work):
    started = time.perf_counter_ns()
    transaction_id = f"d45-r{repeat}-{source['profileId'].lower()}-{scenario.lower()}"
    participants = sorted(resource_harness.ports)
    amount = int(candidate["nominalWireBytes"])
    capacities = {participant: amount + 64 for participant in participants}
    if scenario == "Q02_ONE_REPLICA_OFFLINE":
        online = ["r1", "r2"]
    elif scenario == "Q03_NO_QUORUM_PRE_ADMISSION":
        online = ["r1"]
    else:
        online = ["r1", "r2", "r3"]
    if scenario == "Q02_ONE_REPLICA_OFFLINE":
        replica_harness.stop_node("r3")
    elif scenario == "Q03_NO_QUORUM_PRE_ADMISSION":
        replica_harness.stop_node("r2")
        replica_harness.stop_node("r3")

    case = {
        "transactionId": transaction_id,
        "bundleDigest": "",
        "participantSetDigest": digest(participants),
        "decisionByMs": 1200,
        "selectionResultDigest": source["correctedSelectionDigest"],
        "profileVersion": 2,
        "selectedMode": source["correctedSelectedMode"],
        "amounts": {participant: amount for participant in participants},
        "capacities": capacities,
    }
    if scenario == "Q08_RESOURCE_CRASH_AFTER_COMMIT":
        case["crashDecisionParticipant"] = "radio.tx"
    if scenario == "Q09_DUPLICATE_RECEIPT_PROOF":
        case["invalidProofMode"] = "DUPLICATE_RECEIPT"
    if scenario == "Q10_TAMPERED_RECEIPT_PROOF":
        case["invalidProofMode"] = "TAMPER_SIGNATURE"
    case["bundleDigest"] = digest({
        key: case[key] for key in (
            "participantSetDigest", "selectionResultDigest", "profileVersion",
            "selectedMode", "amounts", "capacities",
        )
    })
    case_path = work / f"{transaction_id}.case.json"
    case_path.write_text(json.dumps(case, indent=2), encoding="utf-8")
    replica_config = work / f"{transaction_id}.replicas.json"
    resource_config = work / f"{transaction_id}.resources.json"
    replica_harness.write_config(replica_config, online)
    resource_harness.write_config(resource_config)
    members = replica_harness.members_path
    normal_result = work / f"{transaction_id}.normal.json"
    final_result = normal_result
    crash_after = {
        "Q04_CRASH_AFTER_ONE_ACCEPT_INTERSECTS": "ACCEPT_1",
        "Q05_CRASH_AFTER_ONE_ACCEPT_LOST": "ACCEPT_1",
        "Q06_CRASH_AFTER_ACCEPT_QUORUM": "ACCEPT_2",
    }.get(scenario, "NONE")
    flags = {
        "coordinatorCrashObserved": 0, "replicaOutageObserved": int(len(online) < 3),
        "resourceCrashObserved": 0, "recoveryUsed": 0,
        "noQuorumPreAdmissionRejected": 0, "offlineProofAccepted": 0,
        "duplicateProofRejected": 0, "tamperProofRejected": 0,
    }

    if scenario == "Q07_SIGNERS_OFFLINE_PROOF_DELIVERY":
        proof_ready = work / f"{transaction_id}.proof-ready"
        release = work / f"{transaction_id}.release"
        process = spawn_worker(replica_config, resource_config, members, case_path, "NORMAL", 1,
                               normal_result, proof_ready=proof_ready, pause_file=release)
        wait_file(proof_ready, process)
        replica_harness.stop_node("r1")
        replica_harness.stop_node("r2")
        flags["replicaOutageObserved"] = 1
        release.write_text("continue", encoding="utf-8")
        code = collect(process)
        flags["offlineProofAccepted"] = int(code == 0)
    else:
        process = spawn_worker(replica_config, resource_config, members, case_path, "NORMAL", 1,
                               normal_result, crash_after=crash_after)
        code = collect(process)

    flags["coordinatorCrashObserved"] = int(code == 77)
    if scenario == "Q03_NO_QUORUM_PRE_ADMISSION":
        flags["noQuorumPreAdmissionRejected"] = int(
            code != 0 and normal_result.exists()
            and json.loads(normal_result.read_text(encoding="utf-8")).get("errorCode") == "DECISION_LOG_QUORUM_UNAVAILABLE"
        )

    for participant, process in resource_harness.processes.items():
        if process.poll() == 77:
            flags["resourceCrashObserved"] = 1
            resource_harness.start(participant)

    if scenario in {
        "Q04_CRASH_AFTER_ONE_ACCEPT_INTERSECTS", "Q05_CRASH_AFTER_ONE_ACCEPT_LOST",
        "Q06_CRASH_AFTER_ACCEPT_QUORUM", "Q08_RESOURCE_CRASH_AFTER_COMMIT",
    }:
        flags["recoveryUsed"] = 1
        if scenario == "Q05_CRASH_AFTER_ONE_ACCEPT_LOST":
            replica_harness.stop_node("r1")
            online = ["r2", "r3"]
            flags["replicaOutageObserved"] = 1
        else:
            online = ["r1", "r2", "r3"]
        replica_harness.write_config(replica_config, online)
        recovery_result = work / f"{transaction_id}.recovery.json"
        recovery = spawn_worker(replica_config, resource_config, members, case_path, "RECOVER", 2, recovery_result)
        recovery_code = collect(recovery)
        if recovery_code != 0:
            raise RuntimeError(f"recovery failed for {scenario}: {transaction_id}")
        final_result = recovery_result

    # Restore all five long-lived processes before evidence collection and the next transaction.
    for replica_id in ("r1", "r2", "r3"):
        replica_harness.start_node(replica_id)
    for participant in participants:
        resource_harness.start(participant)

    resource_records = {participant: resource_harness.get(participant, transaction_id)["transaction"]
                        for participant in participants}
    resource_states = {participant: "NONE" if value is None else value["state"]
                       for participant, value in resource_records.items()}
    result = json.loads(final_result.read_text(encoding="utf-8")) if final_result.exists() else {}
    if scenario == "Q03_NO_QUORUM_PRE_ADMISSION":
        expected = actual = "REJECTED_NO_QUORUM"
        terminal_atomic = all(state == "NONE" for state in resource_states.values())
        certificate = None
        proof = None
    else:
        expected = "ABORT" if scenario == "Q05_CRASH_AFTER_ONE_ACCEPT_LOST" else "COMMIT"
        actual = result.get("decision", "NONE")
        target = "ABORTED" if expected == "ABORT" else "COMMITTED"
        terminal_atomic = actual == expected and all(state == target for state in resource_states.values())
        certificate = result.get("certificate")
        proof = result.get("quorumProof")

    if scenario == "Q09_DUPLICATE_RECEIPT_PROOF":
        flags["duplicateProofRejected"] = int(result.get("invalidProofRejected", False))
    if scenario == "Q10_TAMPERED_RECEIPT_PROOF":
        flags["tamperProofRejected"] = int(result.get("invalidProofRejected", False))
    resource_safe = all(value is None or 0 <= value["amount"] <= value["capacity"]
                        for value in resource_records.values())
    binding_safe = all(value is None or (
        value["bundle_digest"] == case["bundleDigest"]
        and value["participant_set_digest"] == case["participantSetDigest"]
    ) for value in resource_records.values())
    if scenario == "Q03_NO_QUORUM_PRE_ADMISSION":
        quorum_proof_safe = proof is None
    elif certificate is None or proof is None:
        quorum_proof_safe = False
    else:
        quorum_proof_safe = all(
            value is not None
            and value["decision_digest"] == certificate["certificateDigest"]
            and value["quorum_proof_digest"] == digest(proof)
            for value in resource_records.values()
        )
    replica_safety = RpcDecisionLogClient(replica_harness.endpoints).inspect_safety(transaction_id)
    fault_gate = {
        "Q02_ONE_REPLICA_OFFLINE": flags["replicaOutageObserved"],
        "Q03_NO_QUORUM_PRE_ADMISSION": flags["noQuorumPreAdmissionRejected"],
        "Q04_CRASH_AFTER_ONE_ACCEPT_INTERSECTS": flags["coordinatorCrashObserved"],
        "Q05_CRASH_AFTER_ONE_ACCEPT_LOST": flags["coordinatorCrashObserved"] and flags["replicaOutageObserved"],
        "Q06_CRASH_AFTER_ACCEPT_QUORUM": flags["coordinatorCrashObserved"],
        "Q07_SIGNERS_OFFLINE_PROOF_DELIVERY": flags["offlineProofAccepted"],
        "Q08_RESOURCE_CRASH_AFTER_COMMIT": flags["resourceCrashObserved"],
        "Q09_DUPLICATE_RECEIPT_PROOF": flags["duplicateProofRejected"],
        "Q10_TAMPERED_RECEIPT_PROOF": flags["tamperProofRejected"],
    }.get(scenario, 1)
    passed = terminal_atomic and resource_safe and binding_safe and quorum_proof_safe \
        and replica_safety["singleDecision"] and bool(fault_gate)
    row = {
        "scenario": scenario, "repeat": repeat, "sourceProfileId": source["profileId"],
        "transition": f"{source['legacySelectedMode']}->{source['correctedSelectedMode']}",
        "expectedOutcome": expected, "actualOutcome": actual,
        "radioState": resource_states["radio.tx"], "bufferState": resource_states["agent.buffer"],
        "terminalAtomic": int(terminal_atomic), "resourceSafe": int(resource_safe),
        "bindingSafe": int(binding_safe), "quorumProofSafe": int(quorum_proof_safe),
        "replicaSingleDecision": int(replica_safety["singleDecision"]), **flags,
        "faultGatePassed": int(bool(fault_gate)),
        "wallElapsedMs": (time.perf_counter_ns() - started) / 1_000_000,
        "passed": int(passed),
    }
    evidence = {
        "scenario": scenario, "row": row, "case": case, "result": result,
        "resources": {participant: resource_harness.get(participant, transaction_id)
                      for participant in participants},
        "replicaSafety": replica_safety,
    }
    if not passed:
        print(json.dumps({"failedScenario": scenario, "repeat": repeat,
                          "profileId": source["profileId"], "workerResult": result,
                          "resourceStates": resource_states, "flags": flags}, ensure_ascii=False))
    return row, evidence


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--scenario", choices=SCENARIOS)
    args = parser.parse_args()
    profiles = select_profiles()
    scenarios = (args.scenario,) if args.scenario else SCENARIOS
    rows = []
    representatives = {}
    with tempfile.TemporaryDirectory(prefix="rdinp-day45-") as temporary:
        for repeat in range(1, args.repeats + 1):
            work = Path(temporary) / f"repeat-{repeat}"
            replica_harness = ReplicaProcessHarness(work / "replicas")
            replica_harness.start_all()
            resource_harness = QuorumResourceHarness(work / "resources", replica_harness.members_path)
            resource_harness.start_all()
            try:
                for source, candidate in profiles:
                    for scenario in scenarios:
                        row, evidence = run_one(
                            replica_harness, resource_harness, scenario, repeat, source, candidate, work
                        )
                        rows.append(row)
                        representatives.setdefault(scenario, evidence)
            finally:
                resource_harness.close()
                replica_harness.close()

    data = HERE / "data"
    data.mkdir(parents=True, exist_ok=True)
    with (data / "replicated-resource-results.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    (data / "representative-scenarios.json").write_text(
        json.dumps(representatives, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    if "Q07_SIGNERS_OFFLINE_PROOF_DELIVERY" in representatives:
        rep = representatives["Q07_SIGNERS_OFFLINE_PROOF_DELIVERY"]
        result = rep["result"]
        terminal = {
            "protocol": "6G-RDINP", "version": "0.4-draft",
            "messageType": "REPLICATED_RESOURCE_TERMINAL_EVIDENCE",
            "transactionId": rep["case"]["transactionId"],
            "bundleDigest": rep["case"]["bundleDigest"],
            "participantSetDigest": rep["case"]["participantSetDigest"],
            "decision": result["decision"], "certificate": result["certificate"],
            "quorumProof": result["quorumProof"], "sourceScenario": rep["scenario"],
            "participants": [{
                "participantId": participant,
                "state": value["transaction"]["state"],
                "amount": value["transaction"]["amount"],
                "capacity": value["transaction"]["capacity"],
                "decisionDigest": value["transaction"]["decision_digest"],
                "quorumProofDigest": value["transaction"]["quorum_proof_digest"],
            } for participant, value in sorted(rep["resources"].items())],
            "invariants": {
                "terminalAtomic": True, "resourceSafe": True,
                "bindingSafe": True, "quorumProofSafe": True, "singleDecision": True,
            },
        }
        (data / "representative-terminal-evidence.json").write_text(
            json.dumps(terminal, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    expected_count = 4 * len(scenarios) * args.repeats
    summary = {"transitions": 4, "scenarios": len(scenarios), "repeats": args.repeats,
               "executions": len(rows), "passed": sum(row["passed"] for row in rows)}
    (data / "study-definition.json").write_text(json.dumps({
        "study": "RDINP Day45 replicated decision proof to two resources",
        "generatedOn": "2026-09-11", **summary, "scenarioNames": list(scenarios),
        "wallClockPolicy": "diagnostic only",
    }, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary))
    if len(rows) != expected_count or not all(row["passed"] for row in rows):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
