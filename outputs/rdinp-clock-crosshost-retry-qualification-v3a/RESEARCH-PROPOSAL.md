# V3-A research proposal

## Question

Given `B=2`, 250 ms per-attempt delivery bound and nine probe attempts, does the
RDINP implementation produce the exact preregistered success or fail-closed
terminal on 24 cross-host controlled-loss trials, within 5 s per trial and with
complete client–relay–server evidence identity?

## Method

The study combines a finite combinatorial proof, pure regression tests and a
real cross-host UDP implementation-conformance matrix. It separates transport
qualification from clock-interval qualification so that an unsynchronized wall
clock cannot confound the retry result.

Primary endpoint: 24/24 trials pass all exact semantic, attempt, deadline,
fault-activation, ledger-integrity and cross-layer identity gates. Secondary
outputs are local trial latency and exact JSON UDP payload bytes; they are descriptive
and are not used for optional stopping.

## Contribution boundary

A passing result supports a conditional bounded-loss retry implementation and
deterministic fail-closed claim for this Windows/Ubuntu userspace-gateway setup.
It does not prove that a 6G path satisfies `B=2`, does not qualify kernel fault
injection, and does not make a formal clock-offset claim. V3-B must separately
qualify age-propagated clock certificates and then integrate them with RDINP
resource leases.

## Stop and exclusion rules

There are no statistical exclusions. Infrastructure failure, a missing ledger,
an unexpected datagram, a mismatched plan hash or any invalid trial fails the
matrix. The evidence directory is retained and never overwritten. A new run is
a new preregistered run, not a replacement.
