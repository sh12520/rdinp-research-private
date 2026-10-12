# D7 statistical schedule ↔ registered claim registry v1

Status: review-only field compatibility assessment. The assessment does not
change the pinned registry schema, select D7, freeze the protocol, or authorize
a host run.

## Exact metric name mapping

The D7 schedule and candidate registry use different enum labels for the same
three claim dimensions:

| D7 schedule metric | Registry v1 `claimMetric` | Mapping |
| --- | --- | --- |
| `JOINT_D_RMAX` | `JOINT_D_AND_RMAX` | exact enum translation |
| `D` | `RETRY_DISPATCH_LAG` | exact enum translation |
| `RMAX` | `SUCCESSFUL_RESPONSE_LATENCY` | exact enum translation |

Schedule `claimId` and `operationClassId` map directly. The schedule's
`stratumId` resolves to the row's `runtimeStratumId` and `faultStratumId`.

## Blocking mismatch

The D7 schedule explicitly records a combined runtime/fault stratum, while
`rdinp-v3b0-registered-claim-registry.schema.json` v1 permits only
`runtimeStratumId` on each claim. It has no `faultStratumId`. Exporting D7 to
registry v1 would therefore discard the fault stratum or encode it under a
misleading runtime identifier. The local audit marks compatibility false for
this reason; it does not patch or work around the pinned registry.

Registry v1 also does not directly carry several family-wide D7 fields:

- `targetSuccessProbability`, `familyWiseConfidence`, and
  `independentUnitDefinition` need to remain bound in an aggregate preregistration
  record that the registry hash references;
- `claimCountM` must equal the registered claims array length;
- `plannedBlocksPerClaim` must equal each active claim's explicit
  `independentBlockIds` length, without generating IDs from this audit;
- D7's global `retryTransitionsPerBlock` needs an owner-approved expansion rule
  to the registry's per-claim `minimumRetryTransitions`.

The registry's `independentBlockIds` are explicit IDs, not just a numeric N.
They must come from the frozen plan and must not be fabricated to make an array
length match.

## Required follow-up before registry freeze

The research owner must decide whether fault strata are part of simultaneous
claims or are conditions nested within another claim. If they are part of claim
identity, a versioned registry and aggregation-contract update must carry
`faultStratumId` through the registry, plan key, evaluation key, builder, and
coverage checks. In either design, freeze must bind the D7 p/confidence/method,
M, N, independent-unit definition, exclusions, and retry-transition rule to
the same preregistration bytes. No production registry changes are made here.

The compatibility checker uses only local JSON input and standard-library
inspection; the test fixtures are synthetic schema inspections, not
qualification evidence.
