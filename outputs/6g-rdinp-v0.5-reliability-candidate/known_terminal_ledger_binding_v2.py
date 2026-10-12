"""Versioned local co-record audit adding resource-event causal order.

Audit timestamps follow the ledger's clock reads. They are not proved effect
linearization instants and are not mapped to the client's terminal clock.
"""

import json

from jcs_integer_profile import MAX_SAFE
from known_terminal_ledger_binding import (
    EFFECT_EVENTS, audit_known_terminal_ledger_binding as audit_v1,
)


def audit_known_terminal_ledger_binding(plan_raw, trace_raw, pairs, ledger):
    result = audit_v1(plan_raw, trace_raw, pairs, ledger)
    result.update({"localEffectOrderConsistent": False,
                   "serverClockQualified": False,
                   "traceToServerTimeBridgeVerified": False,
                   "eventTimestampIsEffectLinearization": False})
    if not result["valid"]:
        return result
    request = json.loads(pairs[0][0])
    trace = json.loads(trace_raw)
    # Same immutable-known-terminal/co-record assumption as v1. This read does
    # not provide an authenticated snapshot or protect against external edits.
    with ledger._transaction():
        events = ledger.db.execute(
            "SELECT seq,at_ns,event FROM audit WHERE neg_id=? ORDER BY seq",
            (request["negotiationId"],)).fetchall()
    effects = [row for row in events if row[2] in EFFECT_EVENTS]
    expected = (["RESERVATION_CREATED", "COMMIT_APPLIED"]
                if trace["terminal"] == "RESOURCE_COMMITTED"
                else ["RESOURCE_REJECTED"])
    if [row[2] for row in effects] != expected:
        result["errors"].append("resource effect sequence is not reserve-before-commit/rejection")
    for seq, at_ns, _ in effects:
        if type(seq) is not int or not 1 <= seq <= MAX_SAFE:
            result["errors"].append("resource event sequence is not a positive safe integer")
        if type(at_ns) is not int or not 0 <= at_ns <= MAX_SAFE:
            result["errors"].append("resource event server timestamp is not a nonnegative safe integer")
    if not result["errors"]:
        for before, after in zip(effects, effects[1:]):
            if before[0] >= after[0] or before[1] > after[1]:
                result["errors"].append("resource event order or server timestamp regresses")
                break
    result["valid"] = not result["errors"]
    result["ledgerTraceCoRecordConsistent"] = result["valid"]
    result["localEffectOrderConsistent"] = result["valid"]
    return result
