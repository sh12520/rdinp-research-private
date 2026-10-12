"""Unapproved option-C mapping for an expired INTENT replay.

This is a local decision aid, not an HTTP endpoint or signed resource oracle.
"""


TYPE = "urn:6g-rdinp:problem:reservation-expired"
PROBLEM = {"type": TYPE, "title": "Reservation expired", "status": 410}


def map_local_error(error_code):
    """Map only the exact local expiry exception to a draft HTTP problem."""
    if error_code != "RESERVATION_EXPIRED":
        raise ValueError("unsupported local error for option-C mapping")
    return dict(PROBLEM)


def classify(problem, outstanding_phase_id, commit_may_have_been_sent):
    """Classify one correlated HTTP problem, without authority claims.

    The caller must separately check that this HTTP response belongs to its
    outstanding request. An unsigned problem cannot prove remote effects.
    """
    result = {"valid": False, "localTerminal": None,
              "authoritativeResourceDecision": False,
              "commitEffectProvenAbsent": False,
              "eligibleForDeadlineSuccess": False}
    if (not isinstance(problem, dict) or set(problem) != set(PROBLEM) or
            problem["type"] != TYPE or type(problem["status"]) is not int or
            problem["status"] != 410 or not isinstance(problem["title"], str) or
            not 1 <= len(problem["title"]) <= 256 or
            outstanding_phase_id != "INTENT_REPLAY" or
            type(commit_may_have_been_sent) is not bool):
        return result
    result["valid"] = True
    result["localTerminal"] = ("RECOVERY_REQUIRED" if commit_may_have_been_sent
                               else "ASSUMPTION_BOUND_EXCEEDED")
    return result
