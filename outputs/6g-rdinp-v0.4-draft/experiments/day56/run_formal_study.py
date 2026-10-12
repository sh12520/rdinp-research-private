from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path


HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
LOGS = DATA / "tlc-logs"
JAR = HERE.parents[3] / "tools" / "tla" / "tla2tools-1.7.2.jar"

CASES = [
    ("bounded-last-success", "RDINP_AbsoluteTimer_bounded.cfg", 0, "No error has been found", None),
    ("B-plus-one-breach", "RDINP_AbsoluteTimer_breach.cfg", 0, "No error has been found", None),
    ("closed-guard-boundary", "RDINP_AbsoluteTimer_boundary.cfg", 0, "No error has been found", None),
    ("overlapping-release-windows", "RDINP_AbsoluteTimer_overlap.cfg", 0, "No error has been found", None),
    ("omit-local-dispatch-bound", "RDINP_AbsoluteTimer_unsafe_omit_local.cfg", 12, "Invariant NoPrematureBreachReject is violated", "NoPrematureBreachReject"),
    ("duplicate-late-response", "RDINP_AbsoluteTimer_unsafe_duplicate.cfg", 12, "Invariant AtMostOneAcceptance is violated", "AtMostOneAcceptance"),
    ("open-final-guard", "RDINP_AbsoluteTimer_unsafe_open_guard.cfg", 12, "Invariant ClosedBoundaryAccepted is violated", "ClosedBoundaryAccepted"),
]


def parse_last(pattern: str, text: str, default: int = 0) -> int:
    matches = re.findall(pattern, text)
    return int(matches[-1]) if matches else default


def main() -> None:
    if not JAR.exists():
        raise SystemExit(f"missing TLC jar: {JAR}")
    LOGS.mkdir(parents=True, exist_ok=True)
    results = []
    for name, config, expected_exit, expected_text, expected_invariant in CASES:
        completed = subprocess.run(
            ["java", "-XX:+UseParallelGC", "-jar", str(JAR), "-workers", "1", "-config", config, "RDINP_AbsoluteTimer.tla"],
            cwd=HERE, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False,
        )
        output = completed.stdout
        (LOGS / f"{Path(config).stem}.log").write_text(output, encoding="utf-8")
        pairs = re.findall(r"(\d+) states generated, (\d+) distinct states found", output)
        generated, distinct = (map(int, pairs[-1]) if pairs else (0, 0))
        invariant = re.search(r"Invariant ([A-Za-z0-9_]+) is violated", output)
        result = {
            "case": name,
            "config": config,
            "classification": "NEGATIVE_CONTROL" if expected_exit else "POSITIVE_MODEL",
            "expectedExit": expected_exit,
            "actualExit": completed.returncode,
            "expectedInvariant": expected_invariant,
            "actualInvariant": invariant.group(1) if invariant else None,
            "generatedStates": generated,
            "distinctStates": distinct,
            "depth": parse_last(r"depth of the complete state graph search is (\d+)", output),
            "traceStates": len(re.findall(r"^State \d+:", output, flags=re.MULTILINE)),
            "passed": completed.returncode == expected_exit and expected_text in output,
            "log": f"tlc-logs/{Path(config).stem}.log",
        }
        results.append(result)
        print(json.dumps(result, ensure_ascii=False))
    (DATA / "model-check-results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    counterexamples = [
        {
            "case": item["case"],
            "violatedInvariant": item["actualInvariant"],
            "traceStates": item["traceStates"],
            "log": item["log"],
            "witnessMeaning": {
                "omit-local-dispatch-bound": "The guard can reject before all B+1 scheduled attempts have been dispatched.",
                "duplicate-late-response": "A valid response can be accepted twice when terminal deduplication is removed.",
                "open-final-guard": "A valid response due exactly at the final guard can be rejected.",
            }[item["case"]],
        }
        for item in results if item["classification"] == "NEGATIVE_CONTROL"
    ]
    (DATA / "minimal-counterexamples.json").write_text(json.dumps(counterexamples, indent=2), encoding="utf-8")
    if not all(item["passed"] for item in results):
        raise SystemExit("one or more TLC cases did not match the oracle")


if __name__ == "__main__":
    main()
