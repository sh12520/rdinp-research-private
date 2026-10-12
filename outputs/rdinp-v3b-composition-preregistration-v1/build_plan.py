#!/usr/bin/env python3
"""Build the frozen RDINP V3-B composition preregistration plan."""

import hashlib
import json
from collections import Counter
from pathlib import Path


VERSION = "composition-preregistration-v1"
B = 2
MAX_ATTEMPTS = (B + 1) ** 2
ATTEMPT_TIMEOUT_MS = 250
TRIAL_DEADLINE_MS = 6000
RESOURCE_LEASE_MS = 4000
RESOURCE_RELEASE_DEADLINE_MS = 7000


SHAPES = {
    "NONE": {
        "attempts": 0,
        "requestDropAttempts": [],
        "responseDropAttempts": [],
        "clientRequests": 0,
        "requestsForwarded": 0,
        "serverResponses": 0,
        "responsesDelivered": 0,
        "completed": False,
    },
    "NO_LOSS": {
        "attempts": 1,
        "requestDropAttempts": [],
        "responseDropAttempts": [],
        "clientRequests": 1,
        "requestsForwarded": 1,
        "serverResponses": 1,
        "responsesDelivered": 1,
        "completed": True,
    },
    "REQUEST_DROP_2": {
        "attempts": 3,
        "requestDropAttempts": [1, 2],
        "responseDropAttempts": [],
        "clientRequests": 3,
        "requestsForwarded": 1,
        "serverResponses": 1,
        "responsesDelivered": 1,
        "completed": True,
    },
    "RESPONSE_DROP_2": {
        "attempts": 3,
        "requestDropAttempts": [],
        "responseDropAttempts": [1, 2],
        "clientRequests": 3,
        "requestsForwarded": 3,
        "serverResponses": 3,
        "responsesDelivered": 1,
        "completed": True,
    },
    "COMPOSED_WORST": {
        "attempts": 9,
        "requestDropAttempts": [1, 2, 4, 5, 7, 8],
        "responseDropAttempts": [3, 6],
        "clientRequests": 9,
        "requestsForwarded": 3,
        "serverResponses": 3,
        "responsesDelivered": 1,
        "completed": True,
    },
    "REQUEST_EXHAUST_9": {
        "attempts": 9,
        "requestDropAttempts": [1, 2, 3, 4, 5, 6, 7, 8, 9],
        "responseDropAttempts": [],
        "clientRequests": 9,
        "requestsForwarded": 0,
        "serverResponses": 0,
        "responsesDelivered": 0,
        "completed": False,
    },
    "RESPONSE_EXHAUST_9": {
        "attempts": 9,
        "requestDropAttempts": [],
        "responseDropAttempts": [1, 2, 3, 4, 5, 6, 7, 8, 9],
        "clientRequests": 9,
        "requestsForwarded": 9,
        "serverResponses": 9,
        "responsesDelivered": 0,
        "completed": False,
    },
}


SCENARIOS = [
    {
        "scenario": "VALID_STABLE_FEASIBLE_NO_LOSS",
        "clockCase": "FORMALLY_QUALIFIED_FRESH",
        "resourceCase": "STABLE_FEASIBLE",
        "epochChangePosition": "NONE",
        "intentShape": "NO_LOSS",
        "commitShape": "NO_LOSS",
        "expectedTerminal": "RESOURCE_COMMITTED",
        "expectedResourceAtTerminal": "CONFIRMED",
        "expectedResourceByReleaseDeadline": "CONFIRMED",
        "agreementRequired": True,
    },
    {
        "scenario": "VALID_STABLE_INFEASIBLE_NO_LOSS",
        "clockCase": "FORMALLY_QUALIFIED_FRESH",
        "resourceCase": "STABLE_INFEASIBLE",
        "epochChangePosition": "NONE",
        "intentShape": "NO_LOSS",
        "commitShape": "NONE",
        "expectedTerminal": "RESOURCE_REJECTED",
        "expectedResourceAtTerminal": "REJECTED",
        "expectedResourceByReleaseDeadline": "REJECTED",
        "agreementRequired": True,
    },
    {
        "scenario": "VALID_EPOCH_BEFORE_RESERVE_REQUEST_B2",
        "clockCase": "FORMALLY_QUALIFIED_FRESH",
        "resourceCase": "EPOCH_CHANGE",
        "epochChangePosition": "BEFORE_RESERVE",
        "intentShape": "REQUEST_DROP_2",
        "commitShape": "NONE",
        "expectedTerminal": "RESOURCE_REJECTED",
        "expectedResourceAtTerminal": "REJECTED",
        "expectedResourceByReleaseDeadline": "REJECTED",
        "agreementRequired": True,
    },
    {
        "scenario": "VALID_EPOCH_AFTER_RESERVE_RESPONSE_B2",
        "clockCase": "FORMALLY_QUALIFIED_FRESH",
        "resourceCase": "EPOCH_CHANGE",
        "epochChangePosition": "AFTER_RESERVE",
        "intentShape": "RESPONSE_DROP_2",
        "commitShape": "NO_LOSS",
        "expectedTerminal": "RESOURCE_COMMITTED",
        "expectedResourceAtTerminal": "CONFIRMED",
        "expectedResourceByReleaseDeadline": "CONFIRMED",
        "agreementRequired": True,
    },
    {
        "scenario": "VALID_COMMIT_REQUEST_B2",
        "clockCase": "FORMALLY_QUALIFIED_FRESH",
        "resourceCase": "STABLE_FEASIBLE",
        "epochChangePosition": "NONE",
        "intentShape": "NO_LOSS",
        "commitShape": "REQUEST_DROP_2",
        "expectedTerminal": "RESOURCE_COMMITTED",
        "expectedResourceAtTerminal": "CONFIRMED",
        "expectedResourceByReleaseDeadline": "CONFIRMED",
        "agreementRequired": True,
    },
    {
        "scenario": "VALID_COMMIT_RESPONSE_B2",
        "clockCase": "FORMALLY_QUALIFIED_FRESH",
        "resourceCase": "STABLE_FEASIBLE",
        "epochChangePosition": "NONE",
        "intentShape": "NO_LOSS",
        "commitShape": "RESPONSE_DROP_2",
        "expectedTerminal": "RESOURCE_COMMITTED",
        "expectedResourceAtTerminal": "CONFIRMED",
        "expectedResourceByReleaseDeadline": "CONFIRMED",
        "agreementRequired": True,
    },
    {
        "scenario": "VALID_TWO_PHASE_COMPOSED_WORST",
        "clockCase": "FORMALLY_QUALIFIED_FRESH",
        "resourceCase": "STABLE_FEASIBLE",
        "epochChangePosition": "NONE",
        "intentShape": "COMPOSED_WORST",
        "commitShape": "COMPOSED_WORST",
        "expectedTerminal": "RESOURCE_COMMITTED",
        "expectedResourceAtTerminal": "CONFIRMED",
        "expectedResourceByReleaseDeadline": "CONFIRMED",
        "agreementRequired": True,
    },
    {
        "scenario": "CLOCK_EXPIRED",
        "clockCase": "EXPIRED",
        "resourceCase": "STABLE_FEASIBLE",
        "epochChangePosition": "NONE",
        "intentShape": "NO_LOSS",
        "commitShape": "NONE",
        "expectedTerminal": "CLOCK_BOUND_REJECTED",
        "expectedResourceAtTerminal": "AVAILABLE",
        "expectedResourceByReleaseDeadline": "AVAILABLE",
        "agreementRequired": True,
    },
    {
        "scenario": "CLOCK_OFFSET_EXCEEDED",
        "clockCase": "OFFSET_EXCEEDED",
        "resourceCase": "STABLE_FEASIBLE",
        "epochChangePosition": "NONE",
        "intentShape": "NO_LOSS",
        "commitShape": "NONE",
        "expectedTerminal": "CLOCK_BOUND_REJECTED",
        "expectedResourceAtTerminal": "AVAILABLE",
        "expectedResourceByReleaseDeadline": "AVAILABLE",
        "agreementRequired": True,
    },
    {
        "scenario": "INTENT_REQUEST_EXHAUST_9",
        "clockCase": "FORMALLY_QUALIFIED_FRESH",
        "resourceCase": "STABLE_FEASIBLE",
        "epochChangePosition": "NONE",
        "intentShape": "REQUEST_EXHAUST_9",
        "commitShape": "NONE",
        "expectedTerminal": "ASSUMPTION_BOUND_EXCEEDED",
        "expectedResourceAtTerminal": "AVAILABLE",
        "expectedResourceByReleaseDeadline": "AVAILABLE",
        "agreementRequired": False,
    },
    {
        "scenario": "INTENT_RESPONSE_EXHAUST_9",
        "clockCase": "FORMALLY_QUALIFIED_FRESH",
        "resourceCase": "STABLE_FEASIBLE",
        "epochChangePosition": "NONE",
        "intentShape": "RESPONSE_EXHAUST_9",
        "commitShape": "NONE",
        "expectedTerminal": "ASSUMPTION_BOUND_EXCEEDED",
        "expectedResourceAtTerminal": "RESERVED",
        "expectedResourceByReleaseDeadline": "EXPIRED",
        "agreementRequired": False,
    },
    {
        "scenario": "COMMIT_RESPONSE_EXHAUST_9",
        "clockCase": "FORMALLY_QUALIFIED_FRESH",
        "resourceCase": "STABLE_FEASIBLE",
        "epochChangePosition": "NONE",
        "intentShape": "NO_LOSS",
        "commitShape": "RESPONSE_EXHAUST_9",
        "expectedTerminal": "ASSUMPTION_BOUND_EXCEEDED",
        "expectedResourceAtTerminal": "CONFIRMED",
        "expectedResourceByReleaseDeadline": "EXPIRED",
        "agreementRequired": False,
    },
]


def phase(shape_name):
    result = dict(SHAPES[shape_name])
    result["shape"] = shape_name
    return result


def canonical_sha256(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build_plan():
    rows = []
    order = 1
    for spec in SCENARIOS:
        for repetition in (1, 2, 3):
            intent = phase(spec["intentShape"])
            commit = phase(spec["commitShape"])
            wire = {}
            for key in ("clientRequests", "requestsForwarded", "serverResponses", "responsesDelivered"):
                wire[key] = intent[key] + commit[key]
            wire["controlledRequestDrops"] = len(intent["requestDropAttempts"]) + len(commit["requestDropAttempts"])
            wire["controlledResponseDrops"] = len(intent["responseDropAttempts"]) + len(commit["responseDropAttempts"])
            wire["logicalDatagramRecords"] = sum(wire[key] for key in ("clientRequests", "requestsForwarded", "serverResponses", "responsesDelivered"))
            row = dict(spec)
            row.update({
                "order": order,
                "trialId": "V3B-%s-R%d" % (spec["scenario"], repetition),
                "repetition": repetition,
                "burstBound": B,
                "maxAttemptsPerRoundTrip": MAX_ATTEMPTS,
                "attemptTimeoutMs": ATTEMPT_TIMEOUT_MS,
                "trialDeadlineMs": TRIAL_DEADLINE_MS,
                "resourceLeaseMs": RESOURCE_LEASE_MS,
                "resourceReleaseDeadlineMs": RESOURCE_RELEASE_DEADLINE_MS,
                "intentPhase": intent,
                "commitPhase": commit,
                "expectedLogicalWire": wire,
                "formalQualificationEligible": spec["clockCase"] == "FORMALLY_QUALIFIED_FRESH" and spec["expectedTerminal"] != "ASSUMPTION_BOUND_EXCEEDED",
            })
            row.pop("intentShape")
            row.pop("commitShape")
            rows.append(row)
            order += 1

    terminal_counts = Counter(row["expectedTerminal"] for row in rows)
    terminal_resource_counts = Counter(row["expectedResourceAtTerminal"] for row in rows)
    release_resource_counts = Counter(row["expectedResourceByReleaseDeadline"] for row in rows)
    plan = {
        "study": "RDINP V3-B clock-loss-resource composition preregistration",
        "version": VERSION,
        "protocol": "6G-RDINP",
        "status": "DESIGN_FROZEN_FORMAL_RUN_BLOCKED",
        "formalRunAuthorized": False,
        "blockingDependency": "A fresh FORMALLY_QUALIFIED clock certificate profile and implemented cross-host kernel topology are not yet available.",
        "researchQuestion": "Under a formally qualified clock-offset bound, bidirectional consecutive-loss bound B<=2, and dynamic resource epochs, can two agents reach an agreed resource-feasible terminal state before a fixed deadline, or terminate deterministically and release temporary resources when assumptions are exceeded?",
        "burstBound": B,
        "attemptBudgetDerivation": "(B+1)^2",
        "maxAttemptsPerRoundTrip": MAX_ATTEMPTS,
        "attemptTimeoutMs": ATTEMPT_TIMEOUT_MS,
        "trialDeadlineMs": TRIAL_DEADLINE_MS,
        "resourceLeaseMs": RESOURCE_LEASE_MS,
        "resourceReleaseDeadlineMs": RESOURCE_RELEASE_DEADLINE_MS,
        "clockProfile": {
            "requiredCertificateType": "FORMALLY_QUALIFIED_BOUNDED_OFFSET_INTERVAL",
            "maximumCertifiedAbsoluteOffsetNs": 100000000,
            "maximumRelativeDriftPpm": 100.0,
            "minimumRemainingValidityNsAtTrialStart": 8000000000,
            "certificateEvidenceHashRequired": True,
            "cryptographicPublisherAuthenticationRequiredForSecurityClaim": True,
        },
        "topologyRequirement": "CROSS_HOST_CLIENT_TO_LINUX_KERNEL_GATEWAY_TO_RESOURCE_OWNER",
        "faultRequirement": "KERNEL_LEVEL_EXACT_DIRECTIONAL_DROP_WITH_PCAP_AND_COUNTER_EVIDENCE",
        "repetitionsPerScenario": 3,
        "scenarioCount": len(SCENARIOS),
        "trialCount": len(rows),
        "summary": {
            "terminalDistribution": dict(sorted(terminal_counts.items())),
            "resourceAtTerminalDistribution": dict(sorted(terminal_resource_counts.items())),
            "resourceByReleaseDeadlineDistribution": dict(sorted(release_resource_counts.items())),
            "agreementRequiredTrials": sum(1 for row in rows if row["agreementRequired"]),
            "assumptionExceededTrials": sum(1 for row in rows if row["expectedTerminal"] == "ASSUMPTION_BOUND_EXCEEDED"),
            "formalQualificationEligibleTrials": sum(1 for row in rows if row["formalQualificationEligible"]),
        },
        "evidenceRequirements": [
            "client and server monotonic event ledgers with hash-chain integrity",
            "fresh clock certificate plus source evidence SHA-256",
            "tc/netfilter configuration and exact packet/drop counters",
            "PCAP identity continuity for every protocol datagram",
            "SQLite resource ledger with integrity_check=ok",
            "equal decision digest whenever agreementRequired=true",
            "deadline and release-deadline checks from local monotonic clocks",
            "immutable package, plan and attempt identity",
        ],
        "trials": rows,
    }
    plan["planSha256"] = canonical_sha256(plan)
    return plan


def main():
    path = Path(__file__).resolve().parent / "v3b-plan.json"
    path.write_text(json.dumps(build_plan(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(str(path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

