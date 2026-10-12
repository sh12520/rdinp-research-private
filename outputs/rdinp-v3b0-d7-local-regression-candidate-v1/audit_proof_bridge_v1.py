"""Read-only example/proof-boundary consistency audit, not a protocol qualification."""
import hashlib
import importlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
Q = "SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED"
PINS = {
    "outputs/rdinp-v05-four-stage-conditional-proof-v1-20260925.md": "064b4a7d5ec3d37a634aba6951a5b0505f776fbdddcb93983ffb97d303870259",
    "outputs/6g-rdinp-v0.5-reliability-candidate/RDINP-PROTOCOL-SPEC-V0.5-CANDIDATE.md": "bf6df69935a54e53e024139515835b9ef55ed989339d1ff1f10cba556dc5f3dc",
    "outputs/6g-rdinp-v0.5-reliability-candidate/NEGOTIATION-STATE-MACHINE.md": "b1cd747600f7fee1bcb0679fa89261ad8c6a470b48e131efc224a75b7d93da41",
    "outputs/6g-rdinp-v0.5-reliability-candidate/RESOURCE-LEDGER-CONTRACT.md": "581012f4a47eb4a40f2e5bbef66d556fb4410f994bc6aea028581f224fa4ff07",
    "outputs/6g-rdinp-v0.5-reliability-candidate/negotiation_phase_plan.py": "dce0a83e3601036bf7d68d4a90822dd20c59fb9893fb79285a5d30552d14ee01",
    "outputs/6g-rdinp-v0.5-reliability-candidate/terminal_publication_budget.py": "b58c2ca592abf6326e00221cf255c5c8aa4b09dd084e46d6bc8bfc8246eccffb",
    "outputs/6g-rdinp-v0.5-reliability-candidate/terminal-publication-budget.schema.json": "3e79765939ec87c333a77e1ab84191e7c6b371e879bed19b57c680cf38af00c1",
    "outputs/6g-rdinp-v0.5-reliability-candidate/examples/b2-four-phase-shared-clock-candidate.json": "c233570ab567d957255e8d4df0445393853386fa4def836f17940ed146db81eb",
    "outputs/6g-rdinp-v0.5-reliability-candidate/examples/b2-terminal-publication-budget-synthetic.json": "acb377f2cbae7f4fb7b32924397da260687b4e6ef22fb1781217b346744d8740",
    "outputs/rdinp-v3b0-clock-qualification-v3-retry-timing-profile-candidate-v1-20260923.json": "e33db0b4a39909300ac5e7fe64053bd19285029b69959585fe8f532e6f675af2",
    "outputs/rdinp-v3b0-d7-ledger-identity-candidate-v1/d7-timing-event-v1-candidate.schema.json": "24a2485d2382fd917faa6af068d29a5f741e36a90b661d49a55f3911679909ff",
    "outputs/rdinp-v3b0-d7-identity-block-candidate-v1/d7-identity-block-v1-candidate.schema.json": "bed0dc1ae8d279a55132336b6c2b97c2d3fca8112f0e85037b0ce9152f8ff32e",
    "outputs/rdinp-v3b0-d7-identity-block-candidate-v1/d7_identity_block_v1.py": "8d9d8d483550d3fc0a5ae9b6eb2033ffd656ccbaea7ca7fc5afdbecfb680331c",
    "outputs/6g-rdinp-v0.5-reliability-candidate/cross_runtime_signed_trace_resource_v2.py": "f8c613bb0476da6ba610266a392cb098cf0245a8858bd8f2de07489c8dbb56b3",
    "outputs/6g-rdinp-v0.5-reliability-candidate/jcs_integer_profile.py": "c05fe9f150734213216743e096566fa0ac114034978be52b51d79bc8dce2841f",
    "outputs/6g-rdinp-v0.5-reliability-candidate/roundtrip_reliability.py": "b5afd990f2e3d3f6543332c4b096a82255b36407bb3f7e11e93eb10d3bc9e169"
}
V05 = "outputs/6g-rdinp-v0.5-reliability-candidate/"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def calculate(profile, plan, publication, raw_schema, block_schema):
    if profile["profileClass"] != "SYNTHETIC_ONLY" or profile["qualificationStatus"] != "NOT_HOST_QUALIFIED":
        raise ValueError("D7 profile qualification promotion")
    if plan["qualificationStatus"] != "SYNTHETIC_ONLY" or plan["resourceLeaseProofStatus"] != "OPEN":
        raise ValueError("phase plan qualification promotion")
    if publication["arithmeticallyConsistent"] is not True or publication["fullProtocolQualified"] is not False or publication["terminalPublicationProofStatus"] != "OPEN":
        raise ValueError("publication arithmetic failed or qualification raised")
    attempts = profile["maxAttempts"]
    rto, lag, latency = (int(profile[name]) for name in
        ("rtoNs","maxRetryDispatchLagNs","maxSuccessfulResponseLatencyNs"))
    operation_deadline = attempts * rto
    worst = (attempts-1) * (rto+lag) + latency
    margin = operation_deadline - worst
    if margin <= 0 or any(int(profile[name]) != value for name,value in
        (("derivedA9OperationDeadlineNs",operation_deadline),
         ("derivedA9WorstCaseCompletionNs",worst),("derivedA9DeadlineMarginNs",margin))):
        raise ValueError("D7 declared derivation does not match arithmetic")
    guards = [(phase["maxAttempts"]-1)*phase["retryIntervalMs"]+phase["cleanExchangeBudgetMs"]
              for phase in plan["phases"]]
    if guards != [phase["completionGuardMs"] for phase in plan["phases"]]:
        raise ValueError("phase guard arithmetic differs")
    source_fields = block_schema["properties"]["sourceBindings"]["required"]
    if "phaseId" in raw_schema["required"] or "phasePlanSha256" in source_fields:
        raise ValueError("new phase binding requires a new reviewed bridge version")
    return {
        "d7SingleOperationExample": {
            "startAnchor":"first initiator sendtoReturnMonoNs; not a phase scheduled-start certificate",
            "responseEndpoint":"semanticDecisionMonoNs; not proven atomic terminal latch",
            "rtoNs":str(rto),"declaredRetryLagCapNs":str(lag),"declaredSuccessfulResponseCapNs":str(latency),
            "operationDeadlineOffsetNs":str(operation_deadline),
            "worstCompletionOffsetNs":str(worst),"strictDeadlineMarginNs":str(margin)},
        "fourPhaseExample": {
            "maxAttempts":[p["maxAttempts"] for p in plan["phases"]],
            "retryIntervalsMs":[p["retryIntervalMs"] for p in plan["phases"]],
            "cleanExchangeBudgetsMs":[p["cleanExchangeBudgetMs"] for p in plan["phases"]],
            "guardsMs":guards,"phaseDeadlinesMs":[p["phaseDeadlineMs"] for p in plan["phases"]],
            "rejectResponseGuardMs":guards[0]+plan["phases"][0]["transitionBudgetMs"]+guards[1],
            "commitResponseGuardMs":sum(guards)+sum(p["transitionBudgetMs"] for p in plan["phases"]),
            "rejectTerminalDeadlineMs":plan["rejectTerminalDeadlineMs"],
            "commitTerminalDeadlineMs":plan["terminalDeadlineMs"],
            "rejectDeclaredPublicationSlackMs":publication["rejectStrictSlackMs"],
            "commitDeclaredPublicationSlackMs":publication["commitStrictSlackMs"],
            "rejectWireDatagrams":plan["rejectMaxWireDatagrams"],
            "commitWireDatagrams":plan["maxWireDatagrams"],
            "leaseMs":plan["resourceLeaseMs"],"releaseBudgetMs":plan["resourceReleaseBudgetMs"]},
        "structuralBoundary": {
            "newRawRequiredFields":len(raw_schema["required"]),
            "newBlockSourceBindings":source_fields,
            "rawRequiresV05PhaseId":False,"blockRequiresV05PhasePlanSha256":False,
            "examplesAreDifferentContractsNotAContradiction":True,
            "unitConversionAloneCreatesNoDeadlineOrIdentityBridge":True},
        "openObligations":[
            "B1: Full phase/negotiation identity and exact signed-message + D7 raw + phase-plan source join.",
            "B2: Scheduled-send anchor, dispatch jitter, clean exchange, transitions and publication bound provenance; prevent double counting.",
            "B3: Real operation-scoped request/response loss streams and timely response for each accepted arrival.",
            "B4: Authenticated stable decisions/receipts and unique atomic stage/terminal latch before immutable cutoff.",
            "B5: Same signed source bytes to authoritative durable resource transaction and effect; external controller linearization.",
            "B6: Server-local lease anchor + usable lease margin + cleanup J+X<=G + outage/clock qualification.",
            "B7: Owner D1-D11 and statistical independent-unit qualification; registered identity is not execution attestation.",
            "B8: Same-intent multiparty atomic outcome, distinct from concurrent independent bilateral allocations."],
        "d7PassImpliesFourPhaseDeadline":False,"d7PassImpliesResourceFeasibility":False,
        "d7PassImpliesConsistentAtomicTerminal":False,"d7PassImpliesHostQualification":False}


def audit():
    output = dict(recordVersion="RDINP-D7-FOUR-PHASE-PROOF-BRIDGE-AUDIT-V1",
        qualificationStatus=Q, valid=False, errors=[], protocolProofComplete=False,
        fullProtocolQualified=False, approvalVerified=False, formalHostRunAllowed=False,
        productionMigrationComplete=False, parametersFrozen=False, sourcePins=PINS)
    try:
        captured = {path:(ROOT/path).read_bytes() for path in PINS}
        for path,digest in PINS.items():
            if sha(captured[path]) != digest:
                raise ValueError("proof bridge source pin drift: "+path)
        sys.path.insert(0,str(ROOT/V05))
        modules = {name:importlib.import_module(name) for name in
                   ("negotiation_phase_plan","terminal_publication_budget")}
        for name,module in modules.items():
            if Path(module.__file__).resolve() != (ROOT/V05/(name+".py")).resolve():
                raise ValueError("unexpected arithmetic module origin")
        plan_raw = captured[V05+"examples/b2-four-phase-shared-clock-candidate.json"]
        plan = json.loads(plan_raw)
        errors = modules["negotiation_phase_plan"].validate_plan(plan)
        if errors:
            raise ValueError("pinned phase plan rejected: "+"; ".join(errors))
        publication = modules["terminal_publication_budget"].audit_terminal_publication_budget(
            plan_raw,captured[V05+"examples/b2-terminal-publication-budget-synthetic.json"])
        output.update(calculate(
            json.loads(captured["outputs/rdinp-v3b0-clock-qualification-v3-retry-timing-profile-candidate-v1-20260923.json"]),
            plan,publication,
            json.loads(captured["outputs/rdinp-v3b0-d7-ledger-identity-candidate-v1/d7-timing-event-v1-candidate.schema.json"]),
            json.loads(captured["outputs/rdinp-v3b0-d7-identity-block-candidate-v1/d7-identity-block-v1-candidate.schema.json"])))
        for path,digest in PINS.items():
            if sha((ROOT/path).read_bytes()) != digest:
                raise ValueError("proof bridge source changed during audit: "+path)
        output["valid"] = True
    except (OSError,ValueError,KeyError,TypeError) as exc:
        output["errors"].append(str(exc))
    return output


if __name__ == "__main__":
    result = audit()
    print(json.dumps(result,sort_keys=True,separators=(",",":")))
    raise SystemExit(0 if result["valid"] else 1)
