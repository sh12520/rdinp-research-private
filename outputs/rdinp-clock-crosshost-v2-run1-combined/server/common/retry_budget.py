#!/usr/bin/env python3
from __future__ import print_function


def round_trip_attempt_budget(burst_bound):
    """Return the attempts needed for a request/response under two lossy directions.

    With at most B consecutive request losses, every B+1 request transmissions
    contain at least one delivered request.  To force B+1 response
    transmissions, and hence at least one delivered response under the same
    response-loss bound, the client needs (B+1)^2 attempts.
    """
    burst_bound = int(burst_bound)
    if burst_bound < 0:
        raise ValueError("burst_bound must be non-negative")
    return (burst_bound + 1) ** 2


def minimum_delivered_requests(attempts, burst_bound):
    attempts = int(attempts)
    burst_bound = int(burst_bound)
    if attempts < 0 or burst_bound < 0:
        raise ValueError("attempts and burst_bound must be non-negative")
    return attempts // (burst_bound + 1)
