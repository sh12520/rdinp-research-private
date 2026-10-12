from __future__ import annotations

import csv
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
DATA = HERE / "data"


def main() -> None:
    DATA.mkdir(exist_ok=True)
    vectors = []
    ordinal = 0
    for b in (0, 1, 2):
        for r in (2, 4):
            for s in (2, 4):
                for j_send in (0, 1, 2):
                    for j_recv in (0, 1, 2):
                        for j_guard in (0, 1):
                            ideal = b * r + s
                            response_guard = ideal + j_send + j_recv
                            certified = response_guard + j_guard
                            for boundary, available, admitted in (("EQUALITY", certified, True), ("DEADLINE_MINUS_ONE", certified - 1, False)):
                                ordinal += 1
                                vectors.append({
                                    "vectorId": f"F56-{ordinal:03d}", "B": b, "R": r, "S": s,
                                    "JSend": j_send, "JRecv": j_recv, "JGuard": j_guard,
                                    "legacyBoundMs": ideal, "responseGuardMs": response_guard,
                                    "certifiedDeadlineMs": certified, "boundary": boundary,
                                    "availableDeadlineMs": available, "admitted": admitted,
                                    "passed": (available >= certified) == admitted,
                                })
    (DATA / "refinement-boundary-vectors.json").write_text(json.dumps(vectors, indent=2), encoding="utf-8")
    matrix = [
        ("SCHEDULE_ARMED", "Init / ReleaseSend", "t0 and retry releases", "JSend", "one persistent timer context"),
        ("SEND", "SendDispatch", "t0+iR to actual send", "JSend", "attempt <= B+1; never after certified guard"),
        ("request_datagram_dropped", "item.idx < DropCount", "bounded consecutive losses", "B", "no resource effect"),
        ("response_datagram_received", "NetworkDelivery", "successful exchange to socket", "S", "resource effect may already exist"),
        ("LATE_RESPONSE", "NetworkDelivery with later attempts sent", "old-attempt response", "S", "same logical message remains matchable"),
        ("MATCHING_RESPONSE", "ReceiveDispatch", "socket arrival to application decision", "JRecv", "closed guard and exactly-once acceptance"),
        ("TERMINAL: RESPONSE_ACCEPTED", "ReceiveDispatch / STOP", "positive terminal", "JRecv", "implies resourceApplied"),
        ("TERMINAL: ASSUMPTION_BOUND_EXCEEDED", "GuardDispatch / TIMEOUT_STOP", "negative terminal dispatch", "JGuard", "not a remote ABORT inference"),
        ("LOCAL_SCHEDULER_OVERRUN", "contract violation outside positive model", "local bound breach", "JSend/JRecv/JGuard", "fail closed and record evidence"),
    ]
    with (DATA / "implementation-refinement-matrix.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["implementationEvent", "tlaAction", "semanticRole", "formulaTerm", "obligation"])
        writer.writerows(matrix)
    print(f"generated {len(vectors)} formula boundary vectors and {len(matrix)} refinement mappings")


if __name__ == "__main__":
    main()
