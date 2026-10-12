"""Finite executable semantics for deadline-bounded certified 2PC."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Dict


METHOD_CLASSIC = "classic-2pc"
METHOD_TIMEOUT = "local-timeout-abort"
METHOD_CERTIFIED = "RDINP-DB-C2PC"
METHODS = (METHOD_CLASSIC, METHOD_TIMEOUT, METHOD_CERTIFIED)

NO_CRASH = "NO_CRASH"
BEFORE_DECISION = "BEFORE_DECISION"
AFTER_PREPARE_BEFORE_LOG = "AFTER_PREPARE_BEFORE_LOG"
AFTER_COMMIT_LOG_BEFORE_BROADCAST = "AFTER_COMMIT_LOG_BEFORE_BROADCAST"
MID_BROADCAST = "MID_BROADCAST"


@dataclass(frozen=True)
class RecoveryProfile:
    participant_count: int
    max_consecutive_losses: int
    retry_interval_ms: int
    max_one_way_delay_ms: int
    max_processing_ms: int
    max_clock_skew_ms: int
    max_security_processing_ms: int
    max_recovery_ms: int

    def validate(self) -> None:
        if self.participant_count not in {2, 3}:
            raise ValueError("participant_count must be 2 or 3")
        if self.max_consecutive_losses < 0 or self.retry_interval_ms <= 0:
            raise ValueError("invalid loss/retry bound")
        if min(self.max_one_way_delay_ms, self.max_processing_ms, self.max_clock_skew_ms,
               self.max_security_processing_ms, self.max_recovery_ms) < 0:
            raise ValueError("bounds must be non-negative")


@dataclass(frozen=True)
class CommitScenario:
    case_class: str
    all_yes: bool
    crash_point: str
    consecutive_losses: int
    one_way_delay_ms: int
    processing_ms: int
    clock_uncertainty_ms: int
    security_processing_ms: int
    recovery_ms: int
    available_budget_ms: int
    tampered_certificate: bool = False


def decision_path_bound_ms(profile: RecoveryProfile) -> int:
    profile.validate()
    return (
        profile.max_recovery_ms + profile.max_security_processing_ms
        + profile.max_consecutive_losses * profile.retry_interval_ms
        + profile.max_one_way_delay_ms + profile.max_processing_ms
        + 2 * profile.max_clock_skew_ms
    )


def evaluate(method: str, profile: RecoveryProfile, scenario: CommitScenario) -> Dict[str, object]:
    if method not in METHODS:
        raise ValueError("unknown method")
    profile.validate()
    h = decision_path_bound_ms(profile)
    durable_decision = "ABORT" if (not scenario.all_yes or scenario.crash_point in {BEFORE_DECISION, AFTER_PREPARE_BEFORE_LOG}) else "COMMIT"
    within = (
        scenario.consecutive_losses <= profile.max_consecutive_losses
        and scenario.one_way_delay_ms <= profile.max_one_way_delay_ms
        and scenario.processing_ms <= profile.max_processing_ms
        and scenario.clock_uncertainty_ms <= 2 * profile.max_clock_skew_ms
        and scenario.security_processing_ms <= profile.max_security_processing_ms
        and scenario.recovery_ms <= profile.max_recovery_ms
        and not scenario.tampered_certificate
    )
    admitted = True
    completion = (
        scenario.recovery_ms + scenario.security_processing_ms
        + scenario.consecutive_losses * profile.retry_interval_ms
        + scenario.one_way_delay_ms + scenario.processing_ms
        + scenario.clock_uncertainty_ms
    )

    if method == METHOD_CERTIFIED and scenario.available_budget_ms < h:
        admitted = False
        states = ["REJECTED_BEFORE_PREPARE"] * profile.participant_count
        reason = "INSUFFICIENT_DISTRIBUTED_DECISION_BUDGET"
        terminal_time = 0
    elif method == METHOD_CERTIFIED:
        if within and completion <= scenario.available_budget_ms:
            state = "COMMITTED" if durable_decision == "COMMIT" else "ABORTED"
            states = [state] * profile.participant_count
            reason = "CERTIFIED_DECISION_APPLIED"
            terminal_time = completion
        else:
            states = ["RECOVERY_REQUIRED"] * profile.participant_count
            reason = "ASSUMPTION_BOUND_EXCEEDED" if not scenario.tampered_certificate else "DECISION_CERTIFICATE_INVALID"
            terminal_time = scenario.available_budget_ms
    else:
        if scenario.crash_point == NO_CRASH and within:
            state = "COMMITTED" if durable_decision == "COMMIT" else "ABORTED"
            states = [state] * profile.participant_count
            reason = "COORDINATOR_DECISION_APPLIED"
            terminal_time = min(completion, scenario.available_budget_ms)
        else:
            delivered_count = 1 if scenario.crash_point == MID_BROADCAST and durable_decision == "COMMIT" else 0
            delivered_state = "COMMITTED" if durable_decision == "COMMIT" else "ABORTED"
            missing_state = "BLOCKED_PREPARED" if method == METHOD_CLASSIC else "ABORTED"
            states = [delivered_state] * delivered_count + [missing_state] * (profile.participant_count - delivered_count)
            reason = "COORDINATOR_UNAVAILABLE" if method == METHOD_CLASSIC else "LOCAL_TIMEOUT_ABORT"
            terminal_time = scenario.available_budget_ms

    decisions = {state for state in states if state in {"COMMITTED", "ABORTED"}}
    agreement_violation = len(decisions) > 1
    blocked = any(state == "BLOCKED_PREPARED" for state in states)
    durable_conflict = any(
        (state == "COMMITTED" and durable_decision != "COMMIT")
        or (state == "ABORTED" and durable_decision != "ABORT")
        for state in states
    )
    false_commit = any(state == "COMMITTED" for state in states) and durable_decision != "COMMIT"
    terminal = not blocked
    certified_pass = int(
        method != METHOD_CERTIFIED or (
            (not admitted and states == ["REJECTED_BEFORE_PREPARE"] * profile.participant_count)
            or (within and len(set(states)) == 1 and states[0] in {"COMMITTED", "ABORTED"} and not durable_conflict)
            or (not within and states == ["RECOVERY_REQUIRED"] * profile.participant_count and not false_commit)
        )
    )
    return {
        **asdict(profile), **asdict(scenario), "method": method,
        "decisionPathBoundMs": h, "completionMs": completion,
        "withinAssumptions": int(within), "admitted": int(admitted),
        "durableDecision": durable_decision, "participantStates": ";".join(states),
        "terminalTimeMs": terminal_time, "reasonCode": reason,
        "agreementViolation": int(agreement_violation),
        "durableDecisionConflict": int(durable_conflict),
        "falseCommit": int(false_commit), "blockedAtGuard": int(blocked),
        "terminalByGuard": int(terminal), "recoveryRequired": int("RECOVERY_REQUIRED" in states),
        "certifiedVerificationPassed": certified_pass,
    }


def boundary_scenarios(profile: RecoveryProfile) -> list[CommitScenario]:
    h = decision_path_bound_ms(profile)
    b, d, p = profile.max_consecutive_losses, profile.max_one_way_delay_ms, profile.max_processing_ms
    e2, s, c = 2*profile.max_clock_skew_ms, profile.max_security_processing_ms, profile.max_recovery_ms
    def make(name: str, *, yes=True, crash=NO_CRASH, loss=b, delay=d, processing=p,
             clock=e2, security=s, recovery=c, budget=h, tampered=False):
        return CommitScenario(name, yes, crash, loss, delay, processing, clock, security, recovery, budget, tampered)
    return [
        make("no-failure-commit", recovery=0),
        make("participant-no-abort", yes=False, recovery=0),
        make("crash-before-decision", crash=BEFORE_DECISION),
        make("crash-after-prepare-before-log", crash=AFTER_PREPARE_BEFORE_LOG),
        make("crash-after-commit-log-before-broadcast", crash=AFTER_COMMIT_LOG_BEFORE_BROADCAST),
        make("crash-mid-broadcast", crash=MID_BROADCAST),
        make("exact-decision-bound", crash=AFTER_COMMIT_LOG_BEFORE_BROADCAST),
        make("short-by-1ms", crash=AFTER_COMMIT_LOG_BEFORE_BROADCAST, budget=h-1),
        make("loss-B-plus-1", crash=AFTER_COMMIT_LOG_BEFORE_BROADCAST, loss=b+1),
        make("delay-D-plus-1ms", crash=AFTER_COMMIT_LOG_BEFORE_BROADCAST, delay=d+1),
        make("recovery-C-plus-1ms", crash=AFTER_COMMIT_LOG_BEFORE_BROADCAST, recovery=c+1),
        make("security-S-plus-1ms", crash=AFTER_COMMIT_LOG_BEFORE_BROADCAST, security=s+1),
        make("clock-2E-plus-1ms", crash=AFTER_COMMIT_LOG_BEFORE_BROADCAST, clock=e2+1),
        make("tampered-decision-certificate", crash=AFTER_COMMIT_LOG_BEFORE_BROADCAST, tampered=True),
    ]
