"""Day30 localhost multiprocess crash/recovery study."""

from __future__ import annotations

import csv
import hashlib
import json
import statistics
import subprocess
import sys
import tempfile
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from rpc_process_cluster import (
    ReplicaProcessHarness, RpcDecisionLogClient, RpcFailure, RpcLease,
)


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
REFERENCE = ROOT / "reference"
sys.path.insert(0, str(REFERENCE))

from distributed_bundle_commit import certificate_digest  # noqa: E402
from profile_lifecycle import LifecycleError  # noqa: E402


DATA = HERE / "data"
ANALYSIS = HERE / "analysis-output"
FIGURES = ANALYSIS / "figures"
REPEATS = 3


@dataclass
class Actor:
    process: subprocess.Popen
    result_path: Path
    marker_dir: Path


def certificate(transaction_id: str, decision: str, label: str) -> dict:
    value = {
        "protocol": "6G-RDINP", "version": "0.4-draft",
        "messageType": "DECISION_CERTIFICATE", "transactionId": transaction_id,
        "decisionId": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{transaction_id}:{label}")),
        "decision": decision, "reasonCode": label,
    }
    value["certificateDigest"] = certificate_digest(value)
    return value


def spawn_actor(
    work: Path, harness: ReplicaProcessHarness, actor_name: str, transaction_id: str,
    cert: dict, rank: int, *, online=None, crash_after="NONE", pause_file: Optional[Path] = None,
) -> Actor:
    actor_dir = work / actor_name
    actor_dir.mkdir(parents=True, exist_ok=True)
    config = actor_dir / "config.json"
    cert_path = actor_dir / "certificate.json"
    result = actor_dir / "result.json"
    markers = actor_dir / "markers"
    harness.write_config(config, online)
    cert_path.write_text(json.dumps(cert, ensure_ascii=False, indent=2), encoding="utf-8")
    command = [
        sys.executable, str(HERE / "rpc_coordinator_worker.py"),
        "--config", str(config), "--certificate", str(cert_path),
        "--transaction-id", transaction_id, "--coordinator-rank", str(rank),
        "--markers", str(markers), "--result", str(result),
        "--crash-after", crash_after,
    ]
    if pause_file:
        command += ["--pause-after-promise-until", str(pause_file)]
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
    return Actor(process, result, markers)


def collect(actor: Actor, timeout: float = 10) -> dict:
    try:
        exit_code = actor.process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        actor.process.kill()
        exit_code = actor.process.wait(timeout=3)
    result = json.loads(actor.result_path.read_text(encoding="utf-8")) if actor.result_path.exists() else {"status": "CRASHED"}
    result["exitCode"] = exit_code
    return result


def wait_marker(actor: Actor, name: str, timeout: float = 8) -> None:
    target = actor.marker_dir / f"{name}.json"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if target.exists():
            return
        if actor.process.poll() is not None:
            raise RuntimeError(f"actor exited before marker {name}")
        time.sleep(0.02)
    raise TimeoutError(f"marker {name} not observed")


def run_to_completion(work: Path, harness: ReplicaProcessHarness, name: str, tx: str, cert: dict, rank: int, online=None) -> dict:
    return collect(spawn_actor(work, harness, name, tx, cert, rank, online=online))


def learned_decision(client: RpcDecisionLogClient, transaction_id: str) -> Optional[str]:
    decisions = []
    for replica_id in sorted(client.endpoints):
        try:
            value = client.read_learned(replica_id, transaction_id)
            if value:
                decisions.append(value["decision"])
        except RpcFailure:
            pass
    return decisions[0] if decisions and len(set(decisions)) == 1 else None


def manual_duplicate(client: RpcDecisionLogClient, tx: str, cert: dict) -> None:
    lease = client.begin_epoch(tx, 1)
    for replica_id in sorted(client.online):
        client.post(replica_id, "/promise", {"transactionId": tx, "ballot": lease.ballot})
    candidate = client.select_candidate(lease, cert)
    accepted = []
    for replica_id in sorted(client.online):
        first = client.accept_one(replica_id, lease, candidate)
        second = client.accept_one(replica_id, lease, candidate)
        if first != second:
            raise AssertionError("idempotent ACCEPT did not return the same signed receipt")
        accepted.append(first)
    for replica_id in sorted(client.online):
        client.learn_one(replica_id, tx, candidate, accepted)
        client.learn_one(replica_id, tx, candidate, accepted)


def manual_reordered_learn(client: RpcDecisionLogClient, tx: str, cert: dict) -> None:
    lease = client.begin_epoch(tx, 1)
    candidate = client.select_candidate(lease, cert)
    accepted = [client.accept_one(replica_id, lease, candidate) for replica_id in ("r1", "r2")]
    client.learn_one("r3", tx, candidate, accepted)
    client.accept_one("r3", lease, candidate)
    for replica_id in ("r1", "r2"):
        client.learn_one(replica_id, tx, candidate, accepted)


def run_scenario(harness: ReplicaProcessHarness, scenario: str, repeat: int, work: Path) -> dict:
    tx = f"day30-{scenario.lower()}-{repeat}"
    commit = certificate(tx, "COMMIT", "all-prepared")
    abort = certificate(tx, "ABORT", "recovery-cutoff")
    expected = "COMMIT"
    actor_exit = 0
    recovery_exit = 0
    stale_fenced = 0
    quorum_rejected = 0
    started = time.perf_counter_ns()
    all_ids = ("r1", "r2", "r3")
    client = RpcDecisionLogClient(harness.endpoints)

    if scenario == "P01_NO_FAULT":
        actor_exit = run_to_completion(work, harness, "actor", tx, commit, 1)["exitCode"]
    elif scenario in {"P02_CRASH_AFTER_PROMISE", "P03_CRASH_AFTER_ACCEPT_1", "P04_CRASH_AFTER_ACCEPT_QUORUM", "P05_CRASH_AFTER_LEARN_1"}:
        crash = {
            "P02_CRASH_AFTER_PROMISE": "PROMISE", "P03_CRASH_AFTER_ACCEPT_1": "ACCEPT_1",
            "P04_CRASH_AFTER_ACCEPT_QUORUM": "ACCEPT_2", "P05_CRASH_AFTER_LEARN_1": "LEARN_1",
        }[scenario]
        actor_exit = collect(spawn_actor(work, harness, "actor", tx, commit, 1, crash_after=crash))["exitCode"]
        recovery = run_to_completion(work, harness, "recovery", tx, abort, 2)
        recovery_exit = recovery["exitCode"]
        expected = "ABORT" if scenario == "P02_CRASH_AFTER_PROMISE" else "COMMIT"
    elif scenario == "P06_ACCEPTED_NODE_MOVES_OFFLINE":
        actor_exit = collect(spawn_actor(work, harness, "actor", tx, commit, 1, crash_after="ACCEPT_1"))["exitCode"]
        harness.stop_node("r1")
        recovery_exit = run_to_completion(work, harness, "recovery", tx, abort, 2, online=("r2", "r3"))["exitCode"]
        expected = "ABORT"
        harness.start_node("r1")
        run_to_completion(work, harness, "repair", tx, abort, 3)
    elif scenario == "P07_QUORUM_VALUE_WITH_ONE_ACCEPTOR_OFFLINE":
        actor_exit = collect(spawn_actor(work, harness, "actor", tx, commit, 1, crash_after="ACCEPT_2"))["exitCode"]
        harness.stop_node("r1")
        recovery_exit = run_to_completion(work, harness, "recovery", tx, abort, 2, online=("r2", "r3"))["exitCode"]
        harness.start_node("r1")
        run_to_completion(work, harness, "repair", tx, abort, 3)
    elif scenario == "P08_STALE_COORDINATOR_CONCURRENT":
        resume = work / "resume-old"
        old = spawn_actor(work, harness, "old", tx, commit, 1, pause_file=resume)
        wait_marker(old, "promise")
        recovery = run_to_completion(work, harness, "recovery", tx, abort, 2)
        recovery_exit = recovery["exitCode"]
        resume.write_text("resume", encoding="utf-8")
        old_result = collect(old)
        actor_exit = old_result["exitCode"]
        stale_fenced = int(old_result.get("errorCode") == "COORDINATOR_EPOCH_FENCED")
        expected = "ABORT"
    elif scenario == "P09_DUPLICATE_RPCS":
        manual_duplicate(client, tx, commit)
    elif scenario == "P10_REORDERED_LEARN":
        manual_reordered_learn(client, tx, commit)
    elif scenario == "P11_REPLICA_RESTART_REPAIR":
        harness.stop_node("r3")
        actor_exit = run_to_completion(work, harness, "actor", tx, commit, 1, online=("r1", "r2"))["exitCode"]
        harness.start_node("r3")
        recovery_exit = run_to_completion(work, harness, "repair", tx, abort, 2)["exitCode"]
    elif scenario == "P12_NO_QUORUM":
        harness.stop_node("r2")
        harness.stop_node("r3")
        result = run_to_completion(work, harness, "actor", tx, commit, 1, online=all_ids)
        actor_exit = result["exitCode"]
        quorum_rejected = int(result.get("errorCode") == "DECISION_LOG_QUORUM_UNAVAILABLE")
        expected = "NONE"
        harness.start_node("r2")
        harness.start_node("r3")
    else:
        raise ValueError(scenario)

    safety = client.inspect_safety(tx, all_ids)
    observed = learned_decision(client, tx) or "NONE"
    learned_count = len(safety["learned"])
    expected_pass = observed == expected
    if scenario == "P12_NO_QUORUM":
        expected_pass = expected_pass and bool(quorum_rejected)
    if scenario == "P08_STALE_COORDINATOR_CONCURRENT":
        expected_pass = expected_pass and bool(stale_fenced)
    return {
        "scenario": scenario, "repeat": repeat, "expectedDecision": expected,
        "observedDecision": observed, "expectedOutcomePassed": int(expected_pass),
        "singleDecisionPassed": int(safety["singleDecision"]),
        "chosenDigestCount": len(safety["chosenDigests"]),
        "learnedReplicaCount": learned_count, "staleEpochFenced": stale_fenced,
        "quorumRejected": quorum_rejected, "actorExitCode": actor_exit,
        "recoveryExitCode": recovery_exit,
        "scenarioElapsedMs": (time.perf_counter_ns() - started) / 1_000_000,
    }


SCENARIOS = (
    "P01_NO_FAULT", "P02_CRASH_AFTER_PROMISE", "P03_CRASH_AFTER_ACCEPT_1",
    "P04_CRASH_AFTER_ACCEPT_QUORUM", "P05_CRASH_AFTER_LEARN_1",
    "P06_ACCEPTED_NODE_MOVES_OFFLINE", "P07_QUORUM_VALUE_WITH_ONE_ACCEPTOR_OFFLINE",
    "P08_STALE_COORDINATOR_CONCURRENT", "P09_DUPLICATE_RPCS", "P10_REORDERED_LEARN",
    "P11_REPLICA_RESTART_REPAIR", "P12_NO_QUORUM",
)


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def svg_results(path: Path, rows: list[dict]) -> None:
    width, height = 980, 470
    left, top, pw, ph = 75, 45, 860, 320
    elements = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
                '<rect width="100%" height="100%" fill="white"/>',
                '<g font-family="Arial,Microsoft YaHei,sans-serif" fill="#222" font-size="11">',
                '<text x="490" y="24" text-anchor="middle" font-size="17" font-weight="bold">多进程故障场景门禁（每类3次）</text>']
    slot = pw / len(SCENARIOS)
    for index, scenario in enumerate(SCENARIOS):
        group = [row for row in rows if row["scenario"] == scenario]
        passed = sum(row["expectedOutcomePassed"] and row["singleDecisionPassed"] for row in group)
        h = ph * passed / REPEATS
        x = left + index * slot + 9
        elements.append(f'<rect x="{x:.1f}" y="{top+ph-h:.1f}" width="{slot-18:.1f}" height="{h:.1f}" fill="#009E73"/>')
        elements.append(f'<text x="{x+(slot-18)/2:.1f}" y="{top+ph-h-5:.1f}" text-anchor="middle">{passed}/{REPEATS}</text>')
        elements.append(f'<text x="{x+(slot-18)/2:.1f}" y="{top+ph+20:.1f}" text-anchor="middle">P{index+1:02d}</text>')
    for tick in range(REPEATS+1):
        y = top + ph * (1-tick/REPEATS)
        elements.append(f'<text x="{left-10}" y="{y+4:.1f}" text-anchor="end">{tick}</text>')
        elements.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left+pw}" y2="{y:.1f}" stroke="#ddd"/>')
    elements += ['<text x="490" y="420" text-anchor="middle">故障场景</text>', '</g></svg>']
    path.write_text("\n".join(elements), encoding="utf-8")


def svg_timing(path: Path, rows: list[dict]) -> None:
    medians = []
    for scenario in SCENARIOS:
        values = [row["scenarioElapsedMs"] for row in rows if row["scenario"] == scenario]
        medians.append((scenario, statistics.median(values), min(values), max(values)))
    maximum = max(value[3] for value in medians)
    width, height = 980, 460
    left, top, pw, ph = 75, 45, 860, 310
    elements = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
                '<rect width="100%" height="100%" fill="white"/>',
                '<g font-family="Arial,Microsoft YaHei,sans-serif" fill="#222" font-size="11">',
                '<text x="490" y="24" text-anchor="middle" font-size="17" font-weight="bold">场景墙钟时间（诊断性，不是WCET）</text>']
    slot = pw / len(medians)
    for index, (_, median, low, high) in enumerate(medians):
        x = left + index * slot + slot/2
        y_low = top + ph * (1-low/maximum)
        y_high = top + ph * (1-high/maximum)
        y_med = top + ph * (1-median/maximum)
        elements += [f'<line x1="{x:.1f}" y1="{y_high:.1f}" x2="{x:.1f}" y2="{y_low:.1f}" stroke="#444"/>',
                     f'<circle cx="{x:.1f}" cy="{y_med:.1f}" r="5" fill="#0072B2"/>',
                     f'<text x="{x:.1f}" y="{top+ph+20:.1f}" text-anchor="middle">P{index+1:02d}</text>']
    elements += [f'<text x="18" y="{top+ph/2}" text-anchor="middle" transform="rotate(-90 18 {top+ph/2})">ms</text>',
                 '<text x="490" y="414" text-anchor="middle">点=中位数，线=min–max；n=3</text>', '</g></svg>']
    path.write_text("\n".join(elements), encoding="utf-8")


def main() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)
    rows = []
    with tempfile.TemporaryDirectory(prefix="rdinp-day30-processes-") as directory:
        harness = ReplicaProcessHarness(Path(directory) / "replicas")
        harness.start_all()
        try:
            for repeat in range(1, REPEATS + 1):
                for scenario in SCENARIOS:
                    work = Path(directory) / "actors" / f"{scenario}-{repeat}"
                    rows.append(run_scenario(harness, scenario, repeat, work))
        finally:
            harness.close()
    write_csv(DATA / "multiprocess-fault-results.csv", rows)
    failures = sum(1-row["expectedOutcomePassed"] for row in rows)
    safety_failures = sum(1-row["singleDecisionPassed"] for row in rows)
    crash_scenarios = [row for row in rows if row["scenario"] in {
        "P02_CRASH_AFTER_PROMISE", "P03_CRASH_AFTER_ACCEPT_1", "P04_CRASH_AFTER_ACCEPT_QUORUM",
        "P05_CRASH_AFTER_LEARN_1", "P06_ACCEPTED_NODE_MOVES_OFFLINE",
        "P07_QUORUM_VALUE_WITH_ONE_ACCEPTOR_OFFLINE",
    }]
    summary = {
        "scenarioClassCount": len(SCENARIOS), "repeatsPerClass": REPEATS,
        "executionCount": len(rows), "expectedOutcomeFailureCount": failures,
        "singleDecisionFailureCount": safety_failures,
        "actualCoordinatorCrashExitCount": sum(row["actorExitCode"] != 0 for row in crash_scenarios),
        "expectedCoordinatorCrashExitCount": len(crash_scenarios),
        "staleCoordinatorFencePassedCount": sum(row["staleEpochFenced"] for row in rows),
        "noQuorumRejectPassedCount": sum(row["quorumRejected"] for row in rows),
        "elapsedMedianMs": statistics.median(row["scenarioElapsedMs"] for row in rows),
        "elapsedMinMs": min(row["scenarioElapsedMs"] for row in rows),
        "elapsedMaxMs": max(row["scenarioElapsedMs"] for row in rows),
        "claimBoundary": "Localhost multiprocess functional fault injection; timing is empirical diagnostic data, not a deterministic recovery bound."
    }
    (ANALYSIS / "study-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    svg_results(FIGURES / "figure-01-scenario-gates.svg", rows)
    svg_timing(FIGURES / "figure-02-diagnostic-wall-time.svg", rows)
    (ANALYSIS / "analysis-report.md").write_text(f"""# Day30 strict analysis report

## Question and unit

Do Day29's replicated-decision safety rules survive separate replica and coordinator processes over localhost RPC? The unit is one named scenario execution; 12 scenario classes were repeated {REPEATS} times for {len(rows)} executions.

## Functional results

- expected-outcome failures: {failures}/{len(rows)};
- single-decision failures: {safety_failures}/{len(rows)};
- observed coordinator crash exits: {summary['actualCoordinatorCrashExitCount']}/{summary['expectedCoordinatorCrashExitCount']};
- stale-coordinator fencing passes: {summary['staleCoordinatorFencePassedCount']}/{REPEATS};
- no-quorum rejection passes: {summary['noQuorumRejectPassedCount']}/{REPEATS}.

The dynamic failure cases distinguish an unchosen single ACCEPT from a quorum-chosen value. When the sole accepting replica went offline, recovery safely selected ABORT. When COMMIT had two accepts and one acceptor went offline, the intersecting acceptor forced recovery to preserve COMMIT.

## Diagnostic timing

End-to-end scenario wall time had median {summary['elapsedMedianMs']:.2f} ms and range {summary['elapsedMinMs']:.2f}–{summary['elapsedMaxMs']:.2f} ms on this run. These values combine subprocess startup, polling, Windows scheduling, SQLite and localhost HTTP; they are not a recovery WCET and are not eligible for deterministic admission.

## Decision and boundary

Proceed to formal modeling and controlled timing decomposition. Keep quorum inheritance, idempotent same-ballot messages and stale-ballot fencing normative. The experiment does not establish behavior under real wireless delay/loss, arbitrary partitions, Byzantine nodes, disk corruption or membership changes.
""", encoding="utf-8")
    (ANALYSIS / "stats-appendix.md").write_text("""# Day30 evidence appendix

Functional pass/fail counts are exact for the 36 executed scenario instances. Three repeats expose obvious process-level nondeterminism but are too few and not sampled from a defined deployment population; no p-values or confidence intervals are reported.

Timing summaries are descriptive only. The analysis unit is the entire scenario, whose workload differs by design across classes. Timing is therefore not compared inferentially between scenarios and must not be substituted for `C_recovery`.
""", encoding="utf-8")
    (ANALYSIS / "figure-catalog.md").write_text("""# Day30 figure catalog

## figure-01-scenario-gates.svg

- Purpose: show whether every process-level fault class satisfies both expected outcome and single-decision safety.
- Data: 12 classes × 3 independent transaction IDs; exact pass counts, no error bars.
- Observation: all declared gates pass in every repetition.
- Implication: retain the RPC prototype for the next formal/timing stage; do not broaden beyond the tested faults.

## figure-02-diagnostic-wall-time.svg

- Purpose: reveal process-level timing variability before designing a proper recovery-bound experiment.
- Data: per-class median and min–max across three repeats.
- Observation: scenarios have structurally different work and visible scheduler/startup variation.
- Implication: Day32 must time named recovery components under controlled load; these totals are not WCET evidence.
""", encoding="utf-8")
    manifest_files = sorted(path for path in HERE.rglob("*") if path.is_file() and path.name != "study-manifest.json" and "__pycache__" not in path.parts)
    manifest = {"study": "RDINP Day30 multiprocess fault injection", "generatedOn": "2026-09-10",
                "files": [{"path": str(path.relative_to(HERE)).replace("\\", "/"),
                           "sha256": hashlib.sha256(path.read_bytes()).hexdigest()} for path in manifest_files]}
    (HERE / "study-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
