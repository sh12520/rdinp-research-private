# Day60 Phase B1 reference-runtime report

2026-09-19 correction: the B1 model copies its deadline from the plan rather than measuring elapsed time. Its PASS is confined to programmed semantic transitions. `runtime-v2/DEVELOPMENT-RECORD.md` records the omitted exchanges and the revised timing candidate. Do not cite this report as deadline or real-network validation.

## Decision

`DAY60_PHASE_B1_REFERENCE_RUNTIME_PASS`

The deterministic application/resource composition model executed all 72 preregistered rows without changing the Phase-A oracle.

## Results

| Measure | Expected | Observed |
|---|---:|---:|
| trials | 72 | 72 |
| valid trials | 72 | 72 |
| aggregate PCAP-equivalent records | 648 | 648 |
| RESOURCE_COMMITTED | 18 | 18 |
| RESOURCE_REJECTED | 18 | 18 |
| ASSUMPTION_BOUND_EXCEEDED | 36 | 36 |

Resource-effect invariants:

- all 72 final tentative vectors are zero;
- exactly 18 in-bound `AFTER_RESERVE` trials commit the requested vector;
- 18 request-loss B+1 trials have no server observation and no resource effect;
- nine response-loss B+1 `AFTER_RESERVE` trials release the reservation exactly once;
- duplicate INTENT never repeats a semantic resource effect;
- duplicate COMMIT never repeats a commit effect;
- no B+1 trial commits a resource.

## Regression gates

- Phase-A design tests: 12/12 passed;
- Phase-B1 runtime tests: 12/12 passed;
- mutation checks reject an orphan tentative reservation, a false B+1 commit and a packet-count mismatch;
- generated reference matrix: `valid=true`, `errors=[]`.

## Claim boundary

This is an executable reference result, not empirical network evidence. It validates the semantic composition and the internal packet-accounting oracle. It does not validate Linux namespace routing, `xt_limit`, tcpdump capture delivery, scheduler jitter or the closed wall-clock deadline. Those are Phase-B2/Phase-D gates.

Phase B2 must treat `matrix-plan.json` and `composition_oracle.py` as frozen inputs. Any required semantic or packet-formula change returns the work to Phase A instead of modifying expectations after a server run.
