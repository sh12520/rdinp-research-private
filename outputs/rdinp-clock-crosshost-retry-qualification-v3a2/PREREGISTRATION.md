# V3-A2 preregistration: cross-host bounded-retry qualification

## Fixed confirmatory question

For one UDP request/response transaction between a Windows client and an
Ubuntu endpoint, does the fixed budget `A=(B+1)^2=9` terminate consistently
under the preregistered `B=2` request/response loss trajectories, and does it
fail closed before the local deadline when all nine requests or responses are
suppressed?

This phase qualifies the retry mechanism and evidence accounting. It does not
qualify a clock-offset certificate, UTC synchronization, kernel loss injection,
or a deployment-wide loss bound.

## Fixed factors

- eight scenarios, three repetitions each, 24 trials total;
- exactly 25 logical samples per successful trial; loss is injected only for
  target sequence 13 so surrounding no-loss traffic checks state isolation;
- fixed, preregistered interleaved order in `qualification-plan.json`;
- maximum nine probe attempts per trial;
- 250 ms attempt timeout;
- 5 s per-trial local monotonic deadline;
- 120 s matrix local monotonic deadline;
- UDP port 46061;
- application gateway injects loss after receiving a request or before sending
  a response and records every decision.

## Confirmatory success gates

- all 24 trial identifiers occur exactly once at client and gateway;
- all six legal `B<=2` scenario families complete all 25 samples, with target
  sequence 13 terminating on the preregistered attempt;
- the composed legal worst case terminates on attempt 9 in all three repeats;
- both nine-drop scenarios complete sequences 1..12, then terminate sequence 13
  as `ASSUMPTION_BOUND_EXCEEDED` before the 5 s trial deadline without sending
  sequences 14..25, in all three repeats;
- no trial transmits more than nine probe requests;
- exact request-drop, forward, server-response, response-drop and delivery
  counts match the plan for every trial;
- the complete expected five-part identity multisets `(studyRunId, trialId,
  probeId, sequence, attempt)` match exactly at client-send, relay-request,
  server-receive, server-response, relay-response and client-response layers;
- duplicates are failures even when unique-key set projection would appear
  equal, and all identities shared by adjacent layers have equal payload
  SHA-256 values;
- each relay decision is exactly `DROP` or `FORWARD` and equals the decision
  preregistered for that identity;
- both endpoints bind their evidence to the same verified package-manifest
  digest, and Windows/Linux machine-identity hashes establish distinct hosts;
- client, relay and server summaries are valid, their plan digests match, and
  the offline analyzer reports no errors.

Any failed gate invalidates the matrix. A rejected finish is recorded as an
instrument-fidelity/eligibility result, not automatically as a protocol-
behavior failure. Its exact diff is hash-bound, and client, relay and server
terminate through `QUAL_MATRIX_ABORT`.

## Frozen run eligibility and selection policy

- V3-A run 1 remains permanently invalid because an uncontrolled client-send
  to relay-ingress gap altered the preregistered trajectory. It is not pooled
  with V3-A2 and is inconclusive for qualification.
- At most three fresh V3-A2 full-run attempts are permitted.
- Every attempt uses a new run ID and new empty client/host evidence trees.
- Every attempt, including infrastructure-invalid attempts, is archived and
  reported.
- The first attempt passing every infrastructure, source-identity, ledger,
  cross-host and exact instrument-fidelity gate is the confirmatory run.
- No later attempt is started after one qualifies. If none of three is eligible,
  the conclusion is infrastructure qualification failure, not a selected near
  pass.
- A no-loss pilot may reject an already-broken path, but cannot establish that
  a subsequent formal run contains no uncontrolled gap.

Evidence is never overwritten and a failed run must not be retried in the same
directory.

## Interpretation boundary

The matrix reports two separate results: (1) instrument fidelity to the frozen
trajectory, and (2) endpoint behavior under the observed trace. Both are
reported, but instrument-fidelity failure invalidates the confirmatory matrix
even when the client retry recovered. The matrix is a confirmatory test for selected boundary and
failure trajectories plus a separate exhaustive combinatorial unit proof for
all Boolean loss sequences through `B=2`. It does not estimate a population
loss probability, claim kernel-level injection, or show that a target 6G
deployment satisfies the assumed bound.
