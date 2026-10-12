# BOUNDED_OFFSET cross-host qualification plan

Status: protocol arithmetic and negative vectors implemented; real two-host run
pending a second reachable execution endpoint.

Executable probes are provided as `clock_probe_server.py` and
`clock_probe_client.py`. `run_loopback_smoke.py` checks their implementation
locally with an injected 3 ms server timestamp offset; its output is explicitly
non-qualifying loopback evidence.

## Claim to test

Before a `BOUNDED_OFFSET` negotiation starts, the two agents possess a fresh
certificate whose conservative offset interval, plus declared relative drift
over its validity window, is no larger than `profileMaxClockOffsetNs`.

For client send `c1`, server receive `s2`, server send `s3`, client receive
`c4`, one-way delay bound `D` and timestamp error `E`, one probe yields:

```text
request interval = [s2-c1-D-E, s2-c1+E]
response interval = [s3-c4-E, s3-c4+D+E]
sample interval  = intersection(request interval, response interval)
```

All sample intervals are intersected. At certificate expiry, the conservative
absolute offset is:

```text
max(abs(lower), abs(upper)) + ceil(validForNs * maxRelativeDriftPpm / 1e6)
```

The certificate is rejected if any local timestamp order is invalid, a sample
interval is empty, the cross-sample intersection is empty, or the final bound
exceeds the Profile.

## Required real experiment

1. Use two physical or virtual hosts with independent realtime clocks.
2. Record host identity, clock source, synchronization service and current
   synchronization status before the run.
3. Pre-register `D`, `E`, relative drift, sample count, spacing, certificate
   validity and Profile offset bound.
4. Capture raw four-timestamp probes at both endpoints; do not discard failed
   or high-delay samples.
5. Run equality, within-bound and plus-one offset cases. The plus-one case must
   fail before any intent/resource side effect.
6. During a valid certificate window, execute committed, rejected,
   assumption-bound and recovery scenarios with delayed/reordered commit
   receipts.
7. Preserve packet capture, raw clocks, certificate, negotiation events,
   resource ledger and signed terminal evidence under one trial identity.

## Claim boundary

This interval is conditional on the declared one-way delay and timestamp-error
bounds. User-space four-timestamp probing cannot independently prove those
lower-layer assumptions, and loopback/synthetic vectors cannot substitute for
the required two-host evidence.
