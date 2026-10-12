from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AbsoluteRetryContract:
    bounded_losses: int
    retry_interval_ms: int
    successful_response_bound_ms: int

    def __post_init__(self) -> None:
        if self.bounded_losses < 0 or self.retry_interval_ms <= 0 or self.successful_response_bound_ms <= 0:
            raise ValueError("invalid timer contract")

    @property
    def max_attempts(self) -> int:
        return self.bounded_losses + 1

    @property
    def retry_times_ms(self) -> list[int]:
        return [index * self.retry_interval_ms for index in range(self.max_attempts)]

    @property
    def terminal_guard_ms(self) -> int:
        return self.bounded_losses * self.retry_interval_ms + self.successful_response_bound_ms

    def as_candidate(self) -> dict:
        return {
            "timerMode": "ABSOLUTE_RETRY_SCHEDULE",
            "boundedConsecutiveLosses": self.bounded_losses,
            "retryIntervalMs": self.retry_interval_ms,
            "successfulResponseBoundMs": self.successful_response_bound_ms,
            "maxAttempts": self.max_attempts,
            "terminalGuardOffsetMs": self.terminal_guard_ms,
            "sameTimestampPrecedence": "VALID_RESPONSE_BEFORE_RETRY_BEFORE_GUARD",
            "lateResponsePolicy": "ACCEPT_MATCHING_RESPONSE_UNTIL_TERMINAL_GUARD",
        }


def execute(contract: AbsoluteRetryContract, deadline_ms: int, response_at_ms: int | None) -> dict:
    guard = contract.terminal_guard_ms
    if deadline_ms < guard:
        return {"outcome": "REJECTED_TIME_BUDGET", "terminalAtMs": 0, "attemptsSent": 0, "guardMs": guard, "prepareAllowed": False}
    if response_at_ms is not None and response_at_ms <= guard:
        # Strictly earlier retries are sent. A response tied with a retry or the
        # guard is processed first, so no extra retry and no boundary rejection.
        attempts = 1 + sum(1 for moment in contract.retry_times_ms[1:] if moment < response_at_ms)
        return {"outcome": "RESPONSE_ACCEPTED", "terminalAtMs": response_at_ms, "attemptsSent": attempts, "guardMs": guard, "prepareAllowed": True}
    return {"outcome": "ASSUMPTION_BOUND_EXCEEDED", "terminalAtMs": guard, "attemptsSent": contract.max_attempts, "guardMs": guard, "prepareAllowed": True}
