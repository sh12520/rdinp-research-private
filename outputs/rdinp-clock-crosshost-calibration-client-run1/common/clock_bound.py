#!/usr/bin/env python3
from __future__ import print_function

import math


def derive_sample_interval(sample, max_one_way_delay_ns, timestamp_error_ns):
    c1 = int(sample["clientSendNs"])
    s2 = int(sample["serverReceiveNs"])
    s3 = int(sample["serverSendNs"])
    c4 = int(sample["clientReceiveNs"])
    if not (c1 <= c4 and s2 <= s3):
        raise ValueError("non-monotonic local timestamp order")

    # Request: s2 = c1 + d1 + theta, 0 <= d1 <= D.
    request_lower = s2 - c1 - max_one_way_delay_ns - timestamp_error_ns
    request_upper = s2 - c1 + timestamp_error_ns
    # Response: c4 = s3 - theta + d2, 0 <= d2 <= D.
    response_lower = s3 - c4 - timestamp_error_ns
    response_upper = s3 - c4 + max_one_way_delay_ns + timestamp_error_ns
    lower = max(request_lower, response_lower)
    upper = min(request_upper, response_upper)
    return lower, upper, lower <= upper


def derive_certificate(samples, contract):
    enriched = []
    errors = []
    lowers = []
    uppers = []
    delay = int(contract["maxOneWayDelayNs"])
    timestamp_error = int(contract["timestampErrorNs"])
    for index, raw in enumerate(samples, 1):
        item = dict(raw)
        item["sequence"] = int(item.get("sequence", index))
        try:
            lower, upper, valid = derive_sample_interval(item, delay, timestamp_error)
        except ValueError as exc:
            lower, upper, valid = 0, -1, False
            errors.append("sample-%d:%s" % (item["sequence"], str(exc)))
        item["lowerOffsetNs"] = lower
        item["upperOffsetNs"] = upper
        item["intervalValid"] = valid
        enriched.append(item)
        if valid:
            lowers.append(lower)
            uppers.append(upper)
        else:
            errors.append("sample-%d:empty-offset-interval" % item["sequence"])

    intersection_lower = max(lowers) if lowers and not errors else None
    intersection_upper = min(uppers) if uppers and not errors else None
    if intersection_lower is not None and intersection_lower > intersection_upper:
        errors.append("empty-cross-sample-intersection")
        intersection_lower = None
        intersection_upper = None

    valid_for = int(contract["validForNs"])
    relative_drift_ppm = float(contract["maxRelativeDriftPpm"])
    drift_allowance = int(math.ceil(valid_for * relative_drift_ppm / 1000000.0))
    certified = None
    if intersection_lower is not None:
        certified = max(abs(intersection_lower), abs(intersection_upper)) + drift_allowance
        if certified > int(contract["profileMaxClockOffsetNs"]):
            errors.append("profile-clock-offset-bound-exceeded")

    return {
        "protocol": "6G-RDINP",
        "version": "0.4-draft",
        "certificateType": "BOUNDED_OFFSET_INTERVAL",
        "certificateId": contract["certificateId"],
        "initiatorId": contract["initiatorId"],
        "responderId": contract["responderId"],
        "maxOneWayDelayNs": delay,
        "timestampErrorNs": timestamp_error,
        "maxRelativeDriftPpm": relative_drift_ppm,
        "validForNs": valid_for,
        "samples": enriched,
        "intersectionLowerOffsetNs": intersection_lower,
        "intersectionUpperOffsetNs": intersection_upper,
        "driftAllowanceNs": drift_allowance,
        "certifiedAbsoluteOffsetAtExpiryNs": certified,
        "profileMaxClockOffsetNs": int(contract["profileMaxClockOffsetNs"]),
        "valid": not errors,
        "errors": errors,
    }

