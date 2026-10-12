# Day59 resource-aware semantics — strict analysis

## Analysis question

Does the frozen two-agent resource protocol preserve resource feasibility, terminal agreement, idempotent side effects and deadline-bounded termination when the resource epoch is stable or changes once immediately before/after reservation?

## Evidence decision

Decision: `DAY59_RESOURCE_SEMANTICS_PASS` for the preregistered execution domain.

- archive identity matched: `ed274d391d26950e17f8ce44c619dc2c77eb9e2525010230f469ca8267710b4f` (39235 bytes);
- validation identity: `0758c71d53f96a580778588362508930203160cb17175712b4f60c74468a068e`;
- 12/12 trials passed all semantic, resource, agreement, idempotency, deadline and capture gates;
- aggregate PCAP records were 144/144; tcpdump reported 144 captured, 144 received and 0 dropped;
- terminal distribution was 6 `RESOURCE_COMMITTED` and 6 `RESOURCE_REJECTED`, exactly matching the frozen scenario oracle;
- all 12 intent replay checks and all 6 applicable commit replay checks returned byte-equivalent decisions; intent effects occurred exactly 12 times and commit effects exactly 6 times;
- every terminal snapshot had zero tentative CPU and bandwidth, so no orphan reservation remained.

## Scenario-level findings

| Scenario | n | Required/observed terminal | Mean terminal latency ± SD (ms) | Range (ms) | Minimum deadline slack (ms) |
|---|---:|---|---:|---:|---:|
| `STABLE_FEASIBLE` | 3 | `RESOURCE_COMMITTED` | 70.307 ± 9.893 | 60.407–80.193 | 1919.807 |
| `STABLE_INFEASIBLE` | 3 | `RESOURCE_REJECTED` | 36.539 ± 3.927 | 33.709–41.022 | 1958.978 |
| `EPOCH_BEFORE_RESERVE` | 3 | `RESOURCE_REJECTED` | 37.656 ± 0.262 | 37.440–37.948 | 1962.052 |
| `EPOCH_AFTER_RESERVE` | 3 | `RESOURCE_COMMITTED` | 97.346 ± 25.881 | 68.399–118.255 | 1881.745 |

## Mechanism interpretation

The stable-feasible scenario committed once despite two intent transmissions and two commit transmissions. The stable-infeasible scenario rejected without creating a reservation. When epoch 2 arrived before reservation, all three trials evaluated epoch 2 and rejected. When epoch 2 arrived after reservation, all three trials preserved the epoch-1 protected reservation through `REVOKE_PENDING` and committed once; final committed demand used 75% of protected CPU capacity and 60% of protected bandwidth capacity, while tentative allocation returned to zero.

This separates two meanings of resource change. The tested post-reservation update is a non-retroactive admission update: it blocks new infeasible admission but does not erase capacity already promised to an isolated reservation. A physical capacity failure that invalidates existing guarantees was not tested and must not be inferred from this result.

## Timing observation

Across all 12 trials, terminal latency was 60.462 ± 28.945 ms (mean ± sample SD), range 33.709–118.255 ms. The smallest deadline slack was 1881.745 ms in `D59-RS-EPOCH_AFTER_RESERVE-R1`. The two-second deadline therefore had large observed margin on this host; it is an experimental ceiling, not yet a tight protocol parameter.

## Statistical scope

The unit of analysis is one trial. Each scenario has three operational replicates on the same host and fixed topology. These are neither randomized independent samples nor a population sample, and there is no competing mechanism in this matrix. Accordingly, no p-values, population confidence intervals or comparative effect sizes are reported. The defensible evidence is exact oracle agreement plus descriptive timing variability.

## Claim boundary and next decision

Day59 validates the resource state machine under no injected loss. It does not yet validate the composition of resource changes with bounded request/response loss, signatures, multiple independent resource agents, hard capacity failure, mobility or dynamic discovery.

Next decision: authorize the preregistration and implementation of a 72-trial composition matrix crossing two epoch-change positions, `B={0,1,2}`, request/response loss, in-bound/B+1 conditions and three operational replicates. Day58 transport and Day59 resource semantics must remain unchanged in that matrix.
