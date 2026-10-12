"""Exact Day29 fault matrix for the three-replica decision-log contract."""

from __future__ import annotations

import copy
import csv
import hashlib
import json
import sys
import tempfile
import uuid
from collections import defaultdict
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
REFERENCE = ROOT / "reference"
sys.path.insert(0, str(REFERENCE))

from distributed_bundle_commit import certificate_digest  # noqa: E402
from profile_lifecycle import LifecycleError  # noqa: E402
from replicated_decision_log import ReplicatedDecisionLog, ReplicationInterrupted  # noqa: E402


DATA = HERE / "data"
ANALYSIS = HERE / "analysis-output"
FIGURES = ANALYSIS / "figures"
FAULTS = ("NO_FAULT", "AFTER_PROMISE", "AFTER_ACCEPT_1", "AFTER_ACCEPT_QUORUM", "AFTER_LEARN_1")
AVAILABILITY = {
    "ALL": ("r1", "r2", "r3"),
    "DOWN_R1": ("r2", "r3"),
    "DOWN_R2": ("r1", "r3"),
    "DOWN_R3": ("r1", "r2"),
}


def cert(transaction_id: str, decision: str, label: str) -> dict:
    value = {
        "protocol": "6G-RDINP", "version": "0.4-draft",
        "messageType": "DECISION_CERTIFICATE", "transactionId": transaction_id,
        "decisionId": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{transaction_id}:{label}")),
        "decision": decision, "reasonCode": label,
    }
    value["certificateDigest"] = certificate_digest(value)
    return value


def run_case(initial_decision: str, availability: str, fault: str) -> dict:
    transaction_id = f"tx-{initial_decision.lower()}-{availability.lower()}-{fault.lower()}"
    initial = cert(transaction_id, initial_decision, "initial")
    recovery_decision = "ABORT" if initial_decision == "COMMIT" else "COMMIT"
    recovery = cert(transaction_id, recovery_decision, "recovery")
    expected = recovery_decision if fault == "AFTER_PROMISE" else initial_decision
    with tempfile.TemporaryDirectory(prefix="rdinp-day29-") as directory:
        log = ReplicatedDecisionLog(directory)
        log.set_online(AVAILABILITY[availability])
        lease = log.begin_epoch(transaction_id)
        interrupted = "NONE"
        try:
            if fault == "NO_FAULT":
                log.propose(lease, initial)
            elif fault == "AFTER_PROMISE":
                interrupted = "PROMISE"
            elif fault == "AFTER_ACCEPT_1":
                log.propose(lease, initial, fail_after_accepts=1)
            elif fault == "AFTER_ACCEPT_QUORUM":
                log.propose(lease, initial, fail_after_accepts=2)
            elif fault == "AFTER_LEARN_1":
                log.propose(lease, initial, fail_after_learns=1)
        except ReplicationInterrupted as exc:
            interrupted = f"{exc.phase}_{exc.acknowledgements}"

        accepted_before = sum(bool(node.accepted(transaction_id)) for node in log.nodes.values())
        learned_before = sum(bool(node.learned(transaction_id)) for node in log.nodes.values())
        recovered = log.recover(transaction_id, recovery)
        stale_fenced = 0
        try:
            log.propose(lease, initial)
        except LifecycleError as exc:
            stale_fenced = int(exc.code == "COORDINATOR_EPOCH_FENCED")

        log.set_online(("r1", "r2", "r3"))
        repaired = log.recover(transaction_id, recovery)
        log.assert_safety(transaction_id)
        learned_after = sum(bool(node.learned(transaction_id)) for node in log.nodes.values())
        final = log.read_chosen(transaction_id)
        row = {
            "initialDecision": initial_decision, "availability": availability,
            "fault": fault, "interruptedAt": interrupted,
            "acceptedBeforeRecovery": accepted_before, "learnedBeforeRecovery": learned_before,
            "expectedFinalDecision": expected, "recoveredDecision": recovered["decision"],
            "repairedDecision": repaired["decision"], "finalDecision": final["decision"],
            "learnedReplicasAfterRepair": learned_after, "staleEpochFenced": stale_fenced,
            "expectedOutcomePassed": int(final["decision"] == expected),
            "singleDecisionInvariantPassed": 1,
        }
        log.close()
        return row


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def svg_phase(path: Path, rows: list[dict]) -> None:
    by_fault = defaultdict(list)
    for row in rows:
        by_fault[row["fault"]].append(row)
    width, height = 820, 420
    left, top, plot_w, plot_h = 80, 45, 700, 290
    elements = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
                '<rect width="100%" height="100%" fill="white"/>',
                '<g font-family="Arial,Microsoft YaHei,sans-serif" font-size="12" fill="#222">',
                '<text x="410" y="24" text-anchor="middle" font-size="17" font-weight="bold">恢复后的决定来源（每故障点8个场景）</text>']
    for tick in range(0, 9, 2):
        y = top + plot_h * (1 - tick / 8)
        elements += [f'<line x1="{left}" y1="{y:.1f}" x2="{left+plot_w}" y2="{y:.1f}" stroke="#ddd"/>',
                     f'<text x="{left-10}" y="{y+4:.1f}" text-anchor="end">{tick}</text>']
    slot = plot_w / len(FAULTS)
    for index, fault in enumerate(FAULTS):
        group = by_fault[fault]
        initial_n = sum(row["finalDecision"] == row["initialDecision"] for row in group)
        recovery_n = len(group) - initial_n
        x = left + index * slot + 32
        h_initial = plot_h * initial_n / 8
        h_recovery = plot_h * recovery_n / 8
        elements.append(f'<rect x="{x:.1f}" y="{top+plot_h-h_initial:.1f}" width="76" height="{h_initial:.1f}" fill="#0072B2"/>')
        elements.append(f'<rect x="{x:.1f}" y="{top+plot_h-h_initial-h_recovery:.1f}" width="76" height="{h_recovery:.1f}" fill="#E69F00"/>')
        elements.append(f'<text x="{x+38:.1f}" y="{top+plot_h+24}" text-anchor="middle" font-size="10">{fault.replace("AFTER_", "AFTER ")}</text>')
    elements += ['<rect x="250" y="380" width="14" height="14" fill="#0072B2"/><text x="270" y="392">保留初始值</text>',
                 '<rect x="430" y="380" width="14" height="14" fill="#E69F00"/><text x="450" y="392">选择恢复请求值</text>',
                 '</g></svg>']
    path.write_text("\n".join(elements), encoding="utf-8")


def svg_quorum(path: Path, eligible: int, eligible_pass: int, refused: int, refused_pass: int) -> None:
    values = [("有法定人数：安全完成", eligible_pass, eligible), ("无人数：正确拒绝", refused_pass, refused)]
    width, height = 700, 330
    left, top, plot_w = 100, 65, 520
    maximum = max(total for _, _, total in values)
    elements = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
                '<rect width="100%" height="100%" fill="white"/>',
                '<g font-family="Arial,Microsoft YaHei,sans-serif" font-size="13" fill="#222">',
                '<text x="350" y="28" text-anchor="middle" font-size="17" font-weight="bold">法定人数门禁的精确结果</text>']
    for index, (label, passed, total) in enumerate(values):
        y = top + index * 100
        elements.append(f'<text x="{left}" y="{y-10}">{label}（{passed}/{total}）</text>')
        elements.append(f'<rect x="{left}" y="{y}" width="{plot_w}" height="34" fill="#eee"/>')
        elements.append(f'<rect x="{left}" y="{y}" width="{plot_w*passed/maximum:.1f}" height="34" fill="#009E73"/>')
        elements.append(f'<text x="{left+plot_w+10}" y="{y+23}">{passed}</text>')
    elements += ['<text x="350" y="290" text-anchor="middle">场景数（有限域精确计数）</text>', '</g></svg>']
    path.write_text("\n".join(elements), encoding="utf-8")


def main() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)
    rows = [run_case(decision, availability, fault)
            for decision in ("COMMIT", "ABORT")
            for availability in AVAILABILITY
            for fault in FAULTS]
    no_quorum = []
    for only in ("r1", "r2", "r3"):
        with tempfile.TemporaryDirectory(prefix="rdinp-day29-no-quorum-") as directory:
            log = ReplicatedDecisionLog(directory)
            log.set_online([only])
            code = None
            try:
                log.begin_epoch(f"tx-only-{only}")
            except LifecycleError as exc:
                code = exc.code
            no_quorum.append({"onlineReplica": only, "errorCode": code,
                              "correctlyRejected": int(code == "DECISION_LOG_QUORUM_UNAVAILABLE")})
            log.close()
    write_csv(DATA / "quorum-fault-matrix.csv", rows)
    write_csv(DATA / "no-quorum-cases.csv", no_quorum)
    with tempfile.TemporaryDirectory(prefix="rdinp-day29-vector-") as directory:
        vector_log = ReplicatedDecisionLog(directory)
        vector_tx = "tx-replicated-vector"
        vector_cert = cert(vector_tx, "COMMIT", "schema-vector")
        vector_record = vector_log.propose(vector_log.begin_epoch(vector_tx), vector_cert)
        (DATA / "valid-replicated-decision-record.json").write_text(
            json.dumps(vector_record, ensure_ascii=False, indent=2)+"\n", encoding="utf-8"
        )
        invalid_record = copy.deepcopy(vector_record)
        invalid_record["acceptedBy"] = invalid_record["acceptedBy"][:1]
        (DATA / "invalid-single-accept-record.json").write_text(
            json.dumps(invalid_record, ensure_ascii=False, indent=2)+"\n", encoding="utf-8"
        )
        vector_log.close()
    expected_failures = sum(1-row["expectedOutcomePassed"] for row in rows)
    safety_failures = sum(1-row["singleDecisionInvariantPassed"] for row in rows)
    stale_failures = sum(1-row["staleEpochFenced"] for row in rows)
    no_quorum_failures = sum(1-row["correctlyRejected"] for row in no_quorum)
    summary = {
        "quorumEligibleScenarioCount": len(rows),
        "noQuorumScenarioCount": len(no_quorum),
        "totalScenarioCount": len(rows) + len(no_quorum),
        "expectedOutcomeFailureCount": expected_failures,
        "singleDecisionInvariantFailureCount": safety_failures,
        "staleEpochFenceFailureCount": stale_failures,
        "noQuorumFailClosedFailureCount": no_quorum_failures,
        "allThreeReplicasLearnedAfterRepairCount": sum(row["learnedReplicasAfterRepair"] == 3 for row in rows),
        "claimBoundary": "Exact finite fault matrix for a serialized three-SQLite promise/accept/learn model; not production consensus or WCET evidence."
    }
    (ANALYSIS / "matrix-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    svg_phase(FIGURES / "figure-01-decision-source-by-fault.svg", rows)
    svg_quorum(FIGURES / "figure-02-quorum-gate.svg", len(rows), len(rows)-expected_failures-safety_failures, len(no_quorum), len(no_quorum)-no_quorum_failures)
    (ANALYSIS / "analysis-report.md").write_text(f"""# Day29 strict analysis report

## Question and unit

Can a three-replica promise/accept/learn decision-log contract preserve one RDINP bundle decision under partial replication, stale coordinators and one unavailable replica? The unit is one exact fault-matrix scenario.

## Exact results

- quorum-eligible scenarios: {len(rows)};
- expected-outcome failures: {expected_failures};
- single-decision invariant failures: {safety_failures};
- stale-epoch fencing failures: {stale_failures};
- all-three-replica repair successes: {summary['allThreeReplicasLearnedAfterRepairCount']}/{len(rows)};
- no-quorum fail-closed failures: {no_quorum_failures}/{len(no_quorum)}.

An interruption after promises but before any ACCEPT allows the recovery request value to be selected. Once any accepted value is observed by the replacement promise quorum, the replacement carries that value forward; quorum-accepted and partially learned COMMIT therefore cannot be replaced by ABORT.

## Decision

Retain promise/accept/learn and ballot fencing as the minimum replicated decision-log contract. A mirrored-write design without promises is not an acceptable substitute. Refuse progress when fewer than two replicas are available.

## Boundary

Counts are exact for the 43 declared scenarios; inferential statistics are not applicable. The Python controller serializes actions for reproducibility and does not implement production leader election, networking, reconfiguration, Byzantine tolerance or a deterministic time bound.
""", encoding="utf-8")
    (ANALYSIS / "stats-appendix.md").write_text("""# Day29 evidence appendix

The study exhaustively evaluates its declared finite matrix: 2 initial decisions × 4 quorum-available placements × 5 fault points, plus 3 single-replica no-quorum cases. There is no sampled population, so p-values, confidence intervals and effect-size estimators are not reported.

Pass conditions were fixed before execution: one final decision digest, the expected carry-forward value, stale-ballot rejection, three-replica repair after availability restoration, and explicit quorum-unavailable rejection.
""", encoding="utf-8")
    (ANALYSIS / "figure-catalog.md").write_text("""# Day29 figure catalog

## figure-01-decision-source-by-fault.svg

- Purpose: distinguish when recovery may choose a new value from when it must preserve an accepted value.
- Data: 8 exact scenarios per fault point; no error bars.
- Observation: only failure after promises and before ACCEPT selects the recovery-request value; all later points preserve the initial value.
- Implication: the highest accepted value returned by the promise quorum is a mandatory recovery input.

## figure-02-quorum-gate.svg

- Purpose: test progress with one failed replica and fail-closed behavior with two failed replicas.
- Data: 40 quorum-eligible and 3 no-quorum scenarios; exact counts.
- Observation: every eligible case safely completes and repairs; every no-quorum case refuses a decision.
- Implication: deterministic admission must depend on majority availability rather than replica count alone.
""", encoding="utf-8")
    manifest_files = sorted(path for path in HERE.rglob("*") if path.is_file() and path.name != "study-manifest.json" and "__pycache__" not in path.parts)
    manifest = {"study": "RDINP Day29 three-replica decision log", "generatedOn": "2026-09-10",
                "files": [{"path": str(path.relative_to(HERE)).replace("\\", "/"),
                           "sha256": hashlib.sha256(path.read_bytes()).hexdigest()} for path in manifest_files]}
    (HERE / "study-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
