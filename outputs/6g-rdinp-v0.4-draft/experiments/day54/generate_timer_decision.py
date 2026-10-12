from __future__ import annotations

import csv
import json
from pathlib import Path

from timer_semantics import AbsoluteRetryContract, execute


HERE = Path(__file__).resolve().parent
DATA = HERE / "data"


OPTIONS = [
    {
        "option": "ABSOLUTE_RETRY_SCHEDULE", "formula": "B*R+S", "newRequiredField": False,
        "formulaClosure": 5, "semanticClarity": 4, "v04Compatibility": 5,
        "implementationFeasibility": 4, "lowCrossLayerDependency": 5, "formalSimplicity": 5,
        "decision": "SELECTED",
    },
    {
        "option": "EXPLICIT_DETECTION_PLUS_BACKOFF", "formula": "B*(Tdetect+R)+S", "newRequiredField": True,
        "formulaClosure": 5, "semanticClarity": 5, "v04Compatibility": 1,
        "implementationFeasibility": 4, "lowCrossLayerDependency": 5, "formalSimplicity": 3,
        "decision": "REJECTED_VERSION_AND_DOUBLE_TIMER_COST",
    },
    {
        "option": "BOUNDED_LOWER_LAYER_NOTIFICATION", "formula": "B*(Lnotify+R)+S", "newRequiredField": True,
        "formulaClosure": 5, "semanticClarity": 3, "v04Compatibility": 1,
        "implementationFeasibility": 2, "lowCrossLayerDependency": 1, "formalSimplicity": 2,
        "decision": "DEFERRED_CROSS_LAYER_EXTENSION",
    },
]


def main() -> None:
    DATA.mkdir(exist_ok=True)
    for option in OPTIONS:
        option["totalScore"] = sum(option[name] for name in (
            "formulaClosure", "semanticClarity", "v04Compatibility",
            "implementationFeasibility", "lowCrossLayerDependency", "formalSimplicity",
        ))
    with (DATA / "option-comparison.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(OPTIONS[0]))
        writer.writeheader(); writer.writerows(OPTIONS)

    vectors = []
    for b, retry, success in ((0, 4, 12), (1, 8, 20), (2, 4, 12)):
        contract = AbsoluteRetryContract(b, retry, success)
        cases = [
            ("RESPONSE_AT_GUARD", contract.terminal_guard_ms, contract.terminal_guard_ms, "RESPONSE_ACCEPTED"),
            ("DEADLINE_MINUS_ONE", contract.terminal_guard_ms - 1, contract.terminal_guard_ms, "REJECTED_TIME_BUDGET"),
            ("RESPONSE_AFTER_GUARD", contract.terminal_guard_ms, contract.terminal_guard_ms + 1, "ASSUMPTION_BOUND_EXCEEDED"),
            ("RESPONSE_AT_FIRST_RETRY", contract.terminal_guard_ms, retry if b > 0 else 0, "RESPONSE_ACCEPTED"),
        ]
        for scenario, deadline, response_at, expected in cases:
            result = execute(contract, deadline, response_at)
            vectors.append({
                "vectorId": f"B{b}-{scenario}", "B": b, "R": retry, "S": success,
                "scenario": scenario, "deadlineMs": deadline, "responseAtMs": response_at,
                "retryTimesMs": contract.retry_times_ms, "terminalGuardMs": contract.terminal_guard_ms,
                "expectedOutcome": expected, "actualOutcome": result["outcome"],
                "attemptsSent": result["attemptsSent"], "passed": result["outcome"] == expected,
            })
    (DATA / "boundary-vectors.json").write_text(json.dumps(vectors, indent=2), encoding="utf-8")

    counterexamples = [
        {
            "counterexampleId": "CE01_DAY53_TIMEOUT_PLUS_R", "incorrectImplementation": "wait Tdetect=80 then sleep R",
            "B": b, "R": 4, "S": 12, "incorrectPreFinalWaitMs": b * (80 + 4),
            "certifiedLossRecoveryMs": b * 4, "missingMs": b * 80,
            "violatedRule": "No unprofiled wait before retransmission",
        } for b in (1, 2)
    ]
    counterexamples += [
        {
            "counterexampleId": "CE03_GUARD_OPEN_INTERVAL", "incorrectImplementation": "guard accepts only responseAt < guard",
            "B": 1, "R": 8, "S": 20, "responseAtMs": 28, "guardMs": 28,
            "correctOutcome": "RESPONSE_ACCEPTED", "incorrectOutcome": "ASSUMPTION_BOUND_EXCEEDED",
            "violatedRule": "Valid response precedes guard at equality",
        },
        {
            "counterexampleId": "CE04_RETRY_WINS_TIE", "incorrectImplementation": "retry processed before response at same timestamp",
            "B": 2, "R": 4, "S": 12, "responseAtMs": 4,
            "correctAttempts": 1, "incorrectAttempts": 2,
            "violatedRule": "Valid response precedes retry at equality",
        },
        {
            "counterexampleId": "CE05_UNBOUND_LOWER_NOTIFICATION", "incorrectImplementation": "lower-layer failure notification has no certified upper bound",
            "B": 1, "R": 4, "S": 12, "formula": "B*(Lnotify+R)+S", "Lnotify": "UNBOUNDED",
            "violatedRule": "Every time component must have a negotiated finite upper bound",
        },
    ]
    (DATA / "minimal-counterexamples.json").write_text(json.dumps(counterexamples, indent=2), encoding="utf-8")
    selected = max(OPTIONS, key=lambda item: item["totalScore"])
    summary = {
        "options": len(OPTIONS), "selected": selected["option"], "selectedScore": selected["totalScore"],
        "maxScore": 30, "boundaryVectors": len(vectors), "boundaryVectorsPassed": sum(item["passed"] for item in vectors),
        "minimalCounterexamples": len(counterexamples), "productionSchemaChanged": False,
        "nextGate": "DAY55_EXECUTABLE_ABSOLUTE_SCHEDULER",
    }
    (DATA / "decision-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (DATA / "candidate-contracts.json").write_text(json.dumps([
        AbsoluteRetryContract(b, 4, 12).as_candidate() for b in (0, 1, 2)
    ], indent=2), encoding="utf-8")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
