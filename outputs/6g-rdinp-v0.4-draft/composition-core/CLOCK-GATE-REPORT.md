# RDINP V0.4 bounded-offset clock gate report

Date: 2026-09-20

Status: **certificate arithmetic and probe implementation pass; cross-host
qualification pending**.

Completed work:

- closed JSON Schema for a `BOUNDED_OFFSET_INTERVAL` certificate;
- conservative four-timestamp interval derivation under declared one-way delay
  and timestamp-error bounds;
- relative-drift allowance through certificate expiry;
- rejection for invalid local ordering, empty sample intervals, empty
  cross-sample intersection and Profile offset overflow;
- 5/5 arithmetic and negative-vector tests passed;
- 2/2 certificate examples passed JSON Schema validation;
- UDP client/server implementation completed for Python 3.6+;
- three-sample loopback smoke with an injected 3 ms server timestamp offset
  passed, yielding a conservative 4.577824 ms expiry bound in that run.

The loopback result is implementation evidence only. It does not establish a
cross-host clock bound. A release-candidate claim still requires two independent
hosts, preregistered lower-layer delay/timestamp/drift assumptions, packet
capture and a plus-one rejection case before resource mutation.

