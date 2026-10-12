"""Arithmetic gate for an unfrozen two-wave N-party timing plan."""

import re

from group_model import member_set_digest


PHASE_FIELDS = {"requestLossBurstBound", "responseLossBurstBound", "maxAttempts",
                "retryIntervalMs", "cleanExchangeBudgetMs"}
ROOT_FIELDS = {"protocol", "version", "status", "planId", "members",
               "prepareByMember", "decisionByMember", "prepareFanoutMs",
               "prepareCutoffMs", "decisionTransactionMs", "decisionFanoutMs",
               "terminalPublishMs", "terminalDeadlineMs", "resourceLeaseMs",
               "maxWireDatagrams", "qualificationStatus"}


def _positive(value):
    return type(value) is int and 1 <= value <= 9007199254740991


def _phase(phase):
    if not isinstance(phase, dict) or set(phase) != PHASE_FIELDS:
        raise ValueError("closed member phase fields required")
    bq = phase["requestLossBurstBound"]
    br = phase["responseLossBurstBound"]
    if type(bq) is not int or type(br) is not int or not 0 <= bq <= 16 or not 0 <= br <= 16:
        raise ValueError("directional loss bounds must be 0..16")
    for name in ("maxAttempts", "retryIntervalMs", "cleanExchangeBudgetMs"):
        if not _positive(phase[name]):
            raise ValueError("phase timing/count fields must be positive safe integers")
    attempts = (bq + 1) * (br + 1)
    if phase["maxAttempts"] != attempts:
        raise ValueError("phase attempts do not meet bidirectional bound")
    guard = (attempts - 1) * phase["retryIntervalMs"] + phase["cleanExchangeBudgetMs"]
    if guard > 9007199254740991:
        raise ValueError("phase guard exceeds safe integer profile")
    return attempts, guard


def audit_plan(plan):
    result = {"valid": False, "errors": [], "qualified": False}
    try:
        if not isinstance(plan, dict) or set(plan) != ROOT_FIELDS:
            raise ValueError("closed group plan fields required")
        for name, value in {"protocol": "6G-RDINP", "version": "0.6-option-b-candidate",
                            "status": "CANDIDATE", "qualificationStatus": "SYNTHETIC_ONLY"}.items():
            if plan[name] != value:
                raise ValueError(name + " candidate constant mismatch")
        if (not isinstance(plan["planId"], str) or
                not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", plan["planId"])):
            raise ValueError("plan ID must be bounded ASCII")
        member_set_digest(plan["members"])
        members = set(plan["members"])
        if (not isinstance(plan["prepareByMember"], dict) or
                not isinstance(plan["decisionByMember"], dict) or
                set(plan["prepareByMember"]) != members or
                set(plan["decisionByMember"]) != members):
            raise ValueError("both waves must have exactly the frozen member set")
        numeric = ("prepareFanoutMs", "prepareCutoffMs", "decisionTransactionMs",
                   "decisionFanoutMs", "terminalPublishMs", "terminalDeadlineMs",
                   "resourceLeaseMs", "maxWireDatagrams")
        if any(not _positive(plan[name]) for name in numeric):
            raise ValueError("group timing/count fields must be positive safe integers")
        p = [_phase(plan["prepareByMember"][member]) for member in members]
        d = [_phase(plan["decisionByMember"][member]) for member in members]
        prepare_guard = plan["prepareFanoutMs"] + max(item[1] for item in p)
        if plan["prepareCutoffMs"] <= prepare_guard:
            raise ValueError("prepare cutoff must exceed the last guaranteed vote")
        if plan["resourceLeaseMs"] <= plan["prepareCutoffMs"] + plan["decisionTransactionMs"]:
            raise ValueError("lease must exceed latest possible decision transaction")
        terminal_guard = (plan["prepareCutoffMs"] + plan["decisionTransactionMs"] +
                          plan["decisionFanoutMs"] + max(item[1] for item in d) +
                          plan["terminalPublishMs"])
        if terminal_guard > 9007199254740991:
            raise ValueError("terminal guard exceeds safe integer profile")
        if plan["terminalDeadlineMs"] <= terminal_guard:
            raise ValueError("terminal deadline must strictly exceed decision-delivery guard")
        datagrams = 2 * sum(item[0] for item in p + d)
        if plan["maxWireDatagrams"] != datagrams:
            raise ValueError("wire cap must equal two datagrams per attempt upper bound")
        result.update(valid=True, memberCount=len(members),
                      prepareGuardMs=prepare_guard, terminalGuardMs=terminal_guard,
                      maxWireDatagrams=datagrams)
    except (TypeError, ValueError) as exc:
        result["errors"].append(str(exc))
    return result

