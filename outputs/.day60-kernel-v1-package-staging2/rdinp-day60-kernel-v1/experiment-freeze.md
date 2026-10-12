# Day60 kernel composition freeze

## Hypotheses

- H1 safety: no valid trial ends in `RESOURCE_COMMITTED` without a matching
  durable `CONFIRMED` state and equal client/server decision digest.
- H2 bounded liveness: every in-bound trial reaches the registered committed or
  rejected terminal state before its deadline.
- H3 fail-closed behavior: every `B+1` trial ends in
  `ASSUMPTION_BOUND_EXCEEDED`, never acceptance or rejection inferred without a
  confirmed response.
- H4 resource cleanup: every tentative resource created in a `B+1` response-loss
  trial reaches `EXPIRED` before the release deadline; all other `B+1` trials
  leave the ledger `AVAILABLE`.
- H5 exact injection/capture: each trial observes the registered drop counter
  and exact directional wire shape; the matrix totals exactly 648 PCAP records.

## Acceptance rule

The study passes only when all 72 trials are valid, all validator errors are
empty, every per-trial gate is 72, expected and observed aggregate PCAP records
are both 648, tcpdump kernel drops are zero, and the expected terminal/resource
distributions match. Descriptive timing may be reported only after these gates.

## Expected distributions

- terminal states: 36 `ASSUMPTION_BOUND_EXCEEDED`, 18
  `RESOURCE_COMMITTED`, 18 `RESOURCE_REJECTED`;
- resource states: 18 `AVAILABLE`, 18 `CONFIRMED`, 9 `EXPIRED`, 27 `REJECTED`;
- exact injected drops: 108 across the matrix;
- total PCAP records: 648.

No post-hoc change to timing, retransmission count, message sequence, resource
semantics, injector, topology, expected count or validator is permitted after
the privileged matrix begins.
