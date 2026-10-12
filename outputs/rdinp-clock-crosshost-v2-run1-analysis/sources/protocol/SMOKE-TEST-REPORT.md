# Calibration V2 smoke-test report

Date: 2026-09-21

Both tests used independent temporary evidence directories.  No smoke evidence
is shipped as cross-host evidence and neither test constitutes formal
qualification.

## Test 1: no-loss UDP loopback

- logical samples: 25/25
- probe attempts: 25
- finish attempts: 1
- client exit: 0
- server exit: 0
- analyzer: `analysisValid=true`, `errors=[]`
- server termination: `finish-linger-complete`
- RTT min/median/p95/max: 0.273920 / 0.474368 / 0.684800 /
  1.183232 ms
- observed expiry offset bound: 2.244128 ms
- formal qualification: false

## Test 2: deterministic two-direction loss

The relay dropped request attempts `(sequence=2, attempt=1..2)` and response
attempts `(sequence=4, attempt=1..2)`.

- logical samples: 5/5
- probe attempts: 9
- sequence 2 succeeded on attempt 3
- sequence 4 succeeded on attempt 3
- analyzer request-loss lower bound: 2
- analyzer response-loss opportunities: 2
- client exit: 0
- server exit: 0
- analyzer: `analysisValid=true`, `errors=[]`
- server termination: `finish-linger-complete`

This test exercises the retry and cross-layer accounting paths in both
directions.  The exhaustive pure regression test separately verifies the
`(B+1)^2` sufficiency argument for `B` values 0 through 2 and demonstrates an
eight-attempt counterexample for `B=2`.
