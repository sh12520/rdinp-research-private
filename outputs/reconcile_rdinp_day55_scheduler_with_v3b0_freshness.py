#!/usr/bin/env python3
"""Reconcile saved Day55 scheduler evidence with V3-B0 MID freshness arithmetic.

Read-only with respect to study inputs. Writes one new JSON snapshot and refuses
to overwrite it. The Day55 timing maxima are observations, never certified bounds.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DAY55 = ROOT / "outputs" / "6g-rdinp-v0.4-draft" / "experiments" / "day55"
DAY55_MANIFEST = DAY55 / "study-manifest.json"
DAY55_ROWS = DAY55 / "data" / "absolute-scheduler-results.jsonl"
DAY55_SUMMARY = DAY55 / "analysis-output" / "study-summary.json"
DAY55_RUN_SUMMARY = DAY55 / "data" / "absolute-scheduler-run-summary.json"
V3B0_BUDGET = ROOT / "outputs" / "rdinp-v3b0-clock-qualification-v3-observation-window-model-result-v3-20260923.json"
DEFAULT_OUTPUT = ROOT / "outputs" / "rdinp-day55-v3b0-scheduler-freshness-reconciliation-20260923.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_json(path: Path):
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def close_enough(actual, expected, epsilon=1e-9) -> bool:
    return abs(float(actual) - float(expected)) <= epsilon


def drift_pad_ns(age_ns: int, rho_ppb: int) -> int:
    return (age_ns * rho_ppb + 999_999_999) // 1_000_000_000


def freshness_remaining_ns(age_ns: int, validity_ns: int, rho_ppb: int, guard_ns: int) -> int:
    return validity_ns - age_ns - drift_pad_ns(age_ns, rho_ppb) - guard_ns


def main() -> None:
    if DEFAULT_OUTPUT.exists():
        raise SystemExit("refusing to overwrite reconciliation output: {}".format(DEFAULT_OUTPUT))

    manifest = load_json(DAY55_MANIFEST)
    manifest_entries = manifest.get("files")
    if not isinstance(manifest_entries, list) or not manifest_entries:
        raise SystemExit("Day55 manifest has no file entries")

    verified_files = []
    for entry in manifest_entries:
        relative = Path(entry["path"])
        candidate = (DAY55 / relative).resolve()
        if DAY55.resolve() not in candidate.parents:
            raise SystemExit("manifest path escapes Day55 root: {}".format(entry["path"]))
        if not candidate.is_file():
            raise SystemExit("manifest file is missing: {}".format(entry["path"]))
        actual = sha256(candidate)
        if actual != entry["sha256"]:
            raise SystemExit("manifest digest mismatch: {}".format(entry["path"]))
        verified_files.append({"path": entry["path"], "sha256": actual})

    rows = []
    with DAY55_ROWS.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError as error:
                    raise SystemExit("invalid JSONL at line {}: {}".format(line_number, error))
    summary = load_json(DAY55_SUMMARY)
    run_summary = load_json(DAY55_RUN_SUMMARY)
    if len(rows) != summary["executions"] or len(rows) != run_summary["trials"]:
        raise SystemExit("Day55 row count disagrees with saved summaries")
    trial_ids = [row["trialId"] for row in rows]
    if len(set(trial_ids)) != len(trial_ids):
        raise SystemExit("duplicate Day55 trialId")

    outcomes = Counter(row["outcome"] for row in rows)
    late_send_count = 0
    safety_count = 0
    send_diagnostic_pass = 0
    send_jitters = []
    guard_rows = []
    for row in rows:
        sends = [event for event in row["events"] if event.get("event") == "SEND"]
        event_send_jitters = [float(event["jitterMs"]) for event in sends]
        row_send_jitter = max(event_send_jitters) if event_send_jitters else 0.0
        if not close_enough(row["maxSendJitterMs"], row_send_jitter):
            raise SystemExit("send jitter disagrees with events in {}".format(row["trialId"]))
        send_jitters.append(float(row["maxSendJitterMs"]))

        late_sends = sum(
            1 for event in sends if float(event["actualAtMs"]) > float(row["plannedGuardMs"])
        )
        late_send_count += late_sends
        safe = bool(row["stateSafe"]) and late_sends == 0
        safe = safe and int(row["attemptsSent"]) <= int(row["B"]) + 1
        safe = safe and (int(row["deadlineDelta"]) >= 0 or int(row["attemptsSent"]) == 0)
        safety_count += int(safe)
        send_diagnostic_pass += int(bool(row["schedulerDiagnosticPass"]))

        if row["outcome"] in {"ASSUMPTION_BOUND_EXCEEDED", "LOCAL_SCHEDULER_OVERRUN"}:
            guard_rows.append(row)

    guard_jitters = [
        max(0.0, float(row["terminalAtMs"]) - float(row["plannedGuardMs"]))
        for row in guard_rows
    ]
    recomputed = {
        "executions": len(rows),
        "expectedOutcomePassed": sum(bool(row["passed"]) for row in rows),
        "safetyPassed": safety_count,
        "absoluteSchedule": sum(bool(row["absoluteSchedule"]) for row in rows),
        "noUnprofiledWait": sum(bool(row["noUnprofiledWait"]) for row in rows),
        "stateSafe": sum(bool(row["stateSafe"]) for row in rows),
        "lateSends": late_send_count,
        "sendDiagnosticWithin20Ms": send_diagnostic_pass,
        "maxObservedSendJitterMs": max(send_jitters),
        "guardCallbacks": len(guard_rows),
        "guardDispatchWithin20Ms": sum(value <= 20 for value in guard_jitters),
        "maxObservedGuardDispatchJitterMs": max(guard_jitters),
        "outcomes": dict(sorted(outcomes.items())),
    }
    for key in ("executions", "expectedOutcomePassed", "safetyPassed", "absoluteSchedule",
                "noUnprofiledWait", "stateSafe", "lateSends", "sendDiagnosticWithin20Ms",
                "guardCallbacks", "guardDispatchWithin20Ms", "outcomes"):
        if recomputed[key] != summary[key]:
            raise SystemExit("Day55 recomputation disagrees with study-summary.json at {}".format(key))
    run_summary_key_map = {
        "trials": "executions",
        "expectedOutcomePassed": "expectedOutcomePassed",
        "safetyPassed": "safetyPassed",
        "absoluteSchedule": "absoluteSchedule",
        "noUnprofiledWait": "noUnprofiledWait",
        "lateSends": "lateSends",
        "schedulerDiagnosticPass": "sendDiagnosticWithin20Ms",
    }
    for run_key, recomputed_key in run_summary_key_map.items():
        if recomputed[recomputed_key] != run_summary[run_key]:
            raise SystemExit("Day55 recomputation disagrees with run-summary at {}".format(run_key))
    for key in ("maxObservedSendJitterMs", "maxObservedGuardDispatchJitterMs"):
        if not close_enough(recomputed[key], summary[key]):
            raise SystemExit("Day55 recomputation disagrees with study-summary.json at {}".format(key))
    if not close_enough(recomputed["maxObservedSendJitterMs"], run_summary["maxObservedSendJitterMs"]):
        raise SystemExit("Day55 send-jitter maximum disagrees with run-summary")

    budget = load_json(V3B0_BUDGET)
    assumptions = budget["assumptions"]
    freshness = budget["freshness"]
    mid = budget["candidateLifecycleSchedule"]["observations"][0]
    attempts = int(assumptions["maxAttempts"])
    rto_ms = int(assumptions["activationAndLifecycleRtoAreCandidateOnly"])
    target_ns = int(mid["targetMs"]) * 1_000_000
    operation_start_window_ns = int(freshness["maxObservationOperationStartDelayMs"]) * 1_000_000
    retry_bound_ns = attempts * rto_ms * 1_000_000
    base_client_age_ns = target_ns + operation_start_window_ns + retry_bound_ns
    validity_ns = int(freshness["certificateValidityMs"]) * 1_000_000
    minimum_remaining_ns = int(freshness["v3bMinimumRemainingMs"]) * 1_000_000
    rho_ppb = int(freshness["maximumRelativeDriftPpb"])
    guard_ns = 200_000_000
    base_remaining_ns = freshness_remaining_ns(base_client_age_ns, validity_ns, rho_ppb, guard_ns)
    published_remaining_ns = int(freshness["midRemainingAfter200msGuardNs"])
    if base_remaining_ns != published_remaining_ns:
        raise SystemExit("recomputed V3-B0 MID freshness differs from saved timing model")
    if base_remaining_ns - minimum_remaining_ns != int(freshness["midAdmissionMarginOver8000msNs"]):
        raise SystemExit("recomputed MID margin differs from saved timing model")

    low, high = 0, max(1, base_remaining_ns)
    while low < high:
        middle = (low + high + 1) // 2
        remaining = freshness_remaining_ns(base_client_age_ns + middle, validity_ns, rho_ppb, guard_ns)
        if remaining >= minimum_remaining_ns:
            low = middle
        else:
            high = middle - 1
    max_extra_reserve_ns = low
    max_extra_remaining_ns = freshness_remaining_ns(
        base_client_age_ns + max_extra_reserve_ns, validity_ns, rho_ppb, guard_ns
    )
    next_ns_remaining_ns = freshness_remaining_ns(
        base_client_age_ns + max_extra_reserve_ns + 1, validity_ns, rho_ppb, guard_ns
    )
    if max_extra_remaining_ns < minimum_remaining_ns or next_ns_remaining_ns >= minimum_remaining_ns:
        raise SystemExit("MID additive-reserve threshold search failed")

    def decimal_ms_to_ns(value) -> int:
        return int(Decimal(str(value)) * Decimal(1_000_000))

    send_observation_ns = decimal_ms_to_ns(recomputed["maxObservedSendJitterMs"])
    guard_observation_ns = decimal_ms_to_ns(recomputed["maxObservedGuardDispatchJitterMs"])
    examples = []
    for label, observed_ns in (
        ("Day55 max observed send-callback jitter, applied once as hypothetical reserve", send_observation_ns),
        ("Day55 max observed final-guard dispatch jitter, applied once as hypothetical reserve", guard_observation_ns),
    ):
        remaining_ns = freshness_remaining_ns(
            base_client_age_ns + observed_ns, validity_ns, rho_ppb, guard_ns
        )
        examples.append({
            "label": label,
            "observedValueMs": observed_ns / 1_000_000,
            "hypotheticalAdditionalReserveNs": observed_ns,
            "hypotheticalRemainingValidityAfterGuardNs": remaining_ns,
            "hypotheticalMarginOverMinimumRemainingNs": remaining_ns - minimum_remaining_ns,
            "passesArithmeticIfAppliedOnce": remaining_ns >= minimum_remaining_ns,
            "isCertifiedBound": False,
        })

    checks = {
        "day55ManifestEntriesAllMatch": len(verified_files) == len(manifest_entries),
        "day55RawExecutionsMatchSummaries": recomputed["executions"] == summary["executions"],
        "day55DerivedMetricsMatchSavedSummaries": True,
        "v3b0MidFreshnessRecomputedExactly": base_remaining_ns == published_remaining_ns,
        "extraReserveThresholdIsMaximalAtNanosecondResolution": (
            max_extra_remaining_ns >= minimum_remaining_ns and next_ns_remaining_ns < minimum_remaining_ns
        ),
    }
    if not all(checks.values()):
        raise SystemExit("one or more reconciliation checks failed")

    result = {
        "status": "PASS_READ_ONLY_RECONCILIATION",
        "generatedOn": "2026-09-23",
        "scope": "Saved Day55 localhost scheduler evidence reconciled with V3-B0 candidate MID freshness arithmetic; no runtime or remote experiment executed.",
        "inputs": {
            "day55Study": str(DAY55.relative_to(ROOT)).replace("\\", "/"),
            "day55ManifestSha256": sha256(DAY55_MANIFEST),
            "day55RawRowsSha256": sha256(DAY55_ROWS),
            "day55StudySummarySha256": sha256(DAY55_SUMMARY),
            "day55RunSummarySha256": sha256(DAY55_RUN_SUMMARY),
            "day55ManifestEntriesVerified": len(verified_files),
            "v3b0TimingModel": str(V3B0_BUDGET.relative_to(ROOT)).replace("\\", "/"),
            "v3b0TimingModelSha256": sha256(V3B0_BUDGET),
        },
        "day55Recomputed": recomputed,
        "day55Interpretation": {
            "environment": summary["executionEnvironment"],
            "deterministicTimingGate": summary["deterministicTimingGate"],
            "claimBoundary": summary["claimBoundary"],
            "observedMaximaAreCertifiedBounds": False,
        },
        "v3b0CandidateMidArithmetic": {
            "targetAgeNs": target_ns,
            "operationStartWindowReserveNs": operation_start_window_ns,
            "maxAttempts": attempts,
            "candidateRtoMs": rto_ms,
            "retryBudgetNs": retry_bound_ns,
            "baseClientCompletionAgeNs": base_client_age_ns,
            "relativeDriftPpb": rho_ppb,
            "freshnessGuardNs": guard_ns,
            "certificateValidityNs": validity_ns,
            "minimumRemainingValidityNs": minimum_remaining_ns,
            "remainingValidityAfterGuardNs": base_remaining_ns,
            "marginOverMinimumRemainingNs": base_remaining_ns - minimum_remaining_ns,
            "largestOneTimeAdditionalAgeReserveNsThatStillPasses": max_extra_reserve_ns,
            "largestReserveRemainingNs": max_extra_remaining_ns,
            "oneNanosecondMoreRemainingNs": next_ns_remaining_ns,
            "sensitivityExamplesNotBounds": examples,
        },
        "checks": checks,
        "limitations": [
            "Day55 is a Windows localhost Node/Python user-space UDP study, not a cross-host, wireless, kernel-loss, or hard-real-time qualification.",
            "Its maxima are finite-sample observations, not WCET bounds or certified scheduling reserves.",
            "Send-callback jitter and final-guard dispatch jitter are different measurements; examples apply each separately once only to illustrate V3-B0 arithmetic sensitivity.",
            "This reconciliation does not validate V3-B0 endpoints, RTO=80ms, the B=2 loss premise, timer dispatch, clock drift, or any remote run.",
        ],
    }
    with DEFAULT_OUTPUT.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
    print(json.dumps({"status": result["status"], "checks": checks,
                      "output": str(DEFAULT_OUTPUT), "sha256": sha256(DEFAULT_OUTPUT)},
                     ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
