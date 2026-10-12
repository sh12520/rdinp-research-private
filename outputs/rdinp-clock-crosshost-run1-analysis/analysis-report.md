# RDINP cross-host clock calibration V1 — run 1 analysis

## Analysis question

Why did the first 25-probe Windows-to-Ubuntu calibration fail, and what design
change is supported by the available cross-layer evidence?

## Key findings

- The client received 21 of 25 responses.  Sequences 3, 11, 22 and 23 timed
  out, for an observed probe-timeout proportion of 16%.
- The supplied Ubuntu terminal evidence reports the same 21 request sequences
  under the same probe identifier.  This exact sequence match supports four
  request-path losses and zero observed response-path losses in this run.
- Successful RTTs were 2.881–7.847 ms with a 3.634 ms median.  Because every
  timeout used a 2 s timer, ordinary successful-delay variation does not
  explain the missing responses.
- The 21 successful samples intersect at a server-minus-client offset interval
  of `[39.713920, 46.557824] ms`.  The file contains a 46.657824 ms expiry
  bound, but it is diagnostic only: the certificate is explicitly invalid.
- The Windows context reports an unsynchronized, stratum-0, free-running clock.
  This does not erase the observed pairwise intervals, but it blocks any
  unsupported long-lived drift claim.

## Mechanism and decision

V1 sent every sample once and the server waited indefinitely for 25 requests.
The failure is therefore a protocol-mechanism failure under observed loss, not
a complete UDP reachability failure.  V2 must add a two-direction bounded retry
budget, exact-attempt idempotency, a bounded completion handshake, server
deadlines and reliable exit-code propagation.  These changes were implemented
in the sibling `rdinp-clock-crosshost-calibration-v2` package.

## Boundary of the claim

This is one sequential run, not a repeated randomized comparison.  It supports
an exact forensic classification for this run only.  It does not estimate a
general packet-loss probability or prove the `B=2` deployment assumption.
The raw 3,347-byte server archive is now retained in the analysis bundle and
matches SHA-256
`96369f9dd22a85286fe835fe05a94d1d9e9ee50dde308bb91bed287e27fb1093`.
Its 21 machine-readable records exactly match the 21 client sequence numbers.
The remaining limitation is experimental rather than archival: this is one
run and cannot establish a stationary loss distribution or a deployment-wide
burst bound.
