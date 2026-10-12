# V3-A2 revision requirements

## Scientific status of run 1

Run 1 must remain permanently classified as an invalid confirmatory run. It
must not be converted into a pass, pooled with a later run, or silently omitted.
The protocol result is inconclusive because the injected trajectory was not the
only observed trajectory.

## Required implementation changes

1. Preserve exact planned-trajectory equality as the instrument-fidelity gate.
2. Evaluate every layer as a multiset (`Counter`), not a set, and compare the
   payload SHA-256 for every identity shared by adjacent layers.
3. Replace the monolithic finish Boolean with an `evaluate_finish` result that
   contains stable reason codes, per-layer counts, and missing/unexpected keys.
4. Persist rejected finish evaluations in a hash-chained rejection ledger and
   return a bounded diagnostic summary in the ACK.
5. Add an explicit matrix-abort control message so client, relay, and server
   terminate promptly after an infrastructure-invalid trial.
6. Rename `serverUniqueForwardedRequests` to `uniqueServerReceives`; the server
   cannot prove the relay's forwarding action from its own receive ledger.
7. Keep any reliable control/telemetry side channel observational only; it must
   not repair, proxy, or change the UDP retry path under test.

## Required regression tests

- A valid `RESPONSE_DROP_1` trial has exact layer counts
  `26/26/26/26/26/25`.
- Removing `(sequence=13, attempt=1)` before relay ingress causes a deterministic
  rejection with `CLIENT_TO_RELAY_INGRESS_GAP` and the exact missing key.
- The same missing key is admissible only when the frozen plan declares it a
  request-side drop; it is not admissible for a response-side drop.
- Duplicate identities and payload-hash substitutions are rejected even when
  unique-key sets appear equal.
- A repeated finish returns the same cached decision and diagnostic digest.
- Abort terminates all three roles within a fixed, tested upper bound.

## Preregistered execution policy for V3-A2

- Freeze the package, plan digest, eligibility rules, and a maximum of **three**
  fresh full-run attempts before the first V3-A2 execution.
- Give every attempt a new run ID and new empty evidence directories.
- Archive and report every attempt, including infrastructure-invalid attempts.
- The first attempt satisfying all infrastructure/instrument-fidelity gates is
  the confirmatory run; later attempts are not started after one qualifies.
- If none of the three attempts is eligible, report infrastructure
  qualification failure; do not select a nearly passing run.
- A preregistered no-loss pilot may detect an already-broken path but is not
  evidence that the formal run will be free of uncontrolled ingress gaps.

## Separated claims

- **Instrument fidelity:** Did the observed cross-layer multiset and payload
  trace exactly match the frozen injection plan?
- **Protocol behavior:** For the actual trace, did the endpoint produce the
  required success or deterministic fail-closed terminal within its deadline?

Both results must be reported. Instrument-fidelity failure invalidates the
confirmatory matrix even if the endpoint retries happened to recover.
