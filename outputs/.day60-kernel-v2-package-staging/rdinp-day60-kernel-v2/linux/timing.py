"""Day60 candidate v2: explicit budgets for every sequential exchange.

E=30ms is network RTT plus service, not server processing alone. Clocks are
same-host CLOCK_MONOTONIC; no distributed-clock claim is made.
"""

VERSION = "day60-composition-v2-candidate"


def contract(bound):
    if type(bound) is not int or bound not in (0, 1, 2):
        raise ValueError("B must be 0, 1 or 2")
    first_guard = 50 * bound + 20 + 30 + 20
    return {
        "version": VERSION,
        "B": bound,
        "maxAttempts": bound + 1,
        "retryMs": 50,
        "sendJitterMs": 20,
        "firstResponseGuardMs": first_guard,
        "cleanExchangeBudgetMs": 70,
        "resourceLeaseMs": first_guard + 140,
        "resourceReleaseDeadlineMs": first_guard + 160,
        "terminalDeadlineMs": first_guard + 210 + 20,
        "guardJitterMs": 20,
    }


def counterexamples():
    return [
        {
            "B": b,
            "firstResponseMs": 70 + 50 * b,
            "intentReplayResponseMs": 100 + 50 * b,
            "commitResponseMs": 130 + 50 * b,
            "commitReplayResponseMs": 160 + 50 * b,
            "oldDeadlineMs": 90 + 50 * b,
            "oldDeadlineViolated": True,
            "candidateDeadlineMs": contract(b)["terminalDeadlineMs"],
        }
        for b in (0, 1, 2)
    ]
