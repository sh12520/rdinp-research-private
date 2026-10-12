# RDINP V3-B0 thesis-scope decision recommendation

Date: 2026-09-26  
Status: **USER-CONFIRMED FOR LOCAL CANDIDATE DRAFTING ONLY — NOT AN OWNER DECISION, PROTOCOL FREEZE, OR RUN AUTHORIZATION**

On 2026-09-26 the user confirmed “确认，请继续”. This is recorded only as agreement to use the recommendations as the working baseline for local draft work; it does not authenticate the user as research owner or authorize a formal host run.

## Recommended thesis scope

Target a publishable, versioned protocol specification whose deterministic claims are explicitly conditional on the registered loss, dispatch, execution, resource, and clock bounds. Report any host/network runs that lack independently justified hard bounds as descriptive observations only. Do not claim that a lab path qualifies general 6G/wireless operation. Keep protocol conformance, resource-state safety, and runtime qualification as separate results.

This is intentionally narrower than “guaranteed reliable over 6G.” It is implementable with a reference model, two endpoints, fault injection, and a tightly scoped lab profile, while keeping unsupported guarantees out of the paper.

## Proposed owner choices for review

| Decision | Recommended candidate | Reason / limit |
|---|---|---|
| D1 | **C — split conditional theorem from any statistical profile** | The conditional theorem remains the primary protocol claim. A statistical runtime profile is separate and optional; it cannot replace the theorem’s assumptions or be reported unless fully preregistered and powered. |
| D2 | **PER_OPERATION_CLASS_PROFILES** | Keep distinct control and freshness-critical profiles. The existing 250 ms control and 80 ms PROBE RTOs are candidate parameters only; use immutable, non-sliding operation deadlines and verify each profile’s retry-budget inequality. They are not host timing guarantees. |
| D3 | **C — no endpoint deadline guarantee until D/Rmax have defensible bounds** | Do not turn observed maxima or synthetic values into hard bounds. Until a bound source is approved, retain the conditional model and report actual host runs as observations, not qualification. |
| D4 | **B — latch trial invalidity locally; report it in FINISH acknowledgement** | Avoid adding a new production wire enum before the owner approves it. Freeze duplicate/late-conflict handling and cache rules in the candidate contract. |
| D5 | **A — retain PREPARED → ACTIVATE** | Start certificate validity only at the agreed activation point, not during chunk transfer. Keep the 10 s lifetime / 8 s admission margin as an unqualified candidate until both implementations and the target domain verify it. |
| D6 | **A — local PEER_OUTCOME_UNCONFIRMED plus bounded TTL cleanup** | A partition cannot guarantee that a refusal or abort reaches the peer. State explicitly that local termination is bounded but peer outcome may remain unknown; do not add protocol rounds merely to imply global agreement. |
| D7 | **Only if the statistical lane is actually in scope:** make each registered runtime/fault stratum a separately accounted claim; preserve stable source `stratumId` in the complete key (**identity option B**). | This is easiest to audit and avoids silently merging source strata. It can increase the multiplicity count M and sample burden; derive M and N from the complete schedule. Candidate planning target for review: p ≥ 0.99 with 95% family-wise confidence. Under the source register’s zero-violation/independent-block calculation, this is already 546 blocks per claim at M=12 and 615 at M=24. If the thesis cannot run and justify that design, defer statistical qualification rather than weaken the target after observing results. |
| D8 | **A — eight timeout→dispatch transitions in every block** when claiming coverage of the A=9 worst legal path | Blocks without the full claimed retry coverage cannot count toward that claim. If coverage is narrowed, narrow the claim too. |
| D9 | **B — define a target-domain Path-MTU floor and a no-fragment policy** | The 1000-byte application payload cap is an additional guard, not proof against IP fragmentation. Require capture/semantic checks that fail closed on fragments; specify the actual path-MTU floor from the selected test domain rather than claiming it is universal. |
| D10 | **B + C, only if available:** controlled signing/provenance plus a two-person approval ledger | Record trust root, authority, revocation/rotation, and implementation provenance. A bare SHA-256 proves byte identity, not who approved it or which code executed. If institutional signing/review is unavailable, keep approval provenance `UNVERIFIED` and do not call the plan frozen. |
| D11 | **B + L2 + S1**; `NO_ADDITIONAL_RESERVE`; use `TERMINAL_LATCH` for RTO, operation-deadline, and Rmax completion endpoints; record semantic-decision time separately; require `SERIALIZABLE_READ_AND_LATCH`. | Retire an attempt at RTO; only a unique atomic terminal latch strictly before all applicable cutoffs wins. Late processing fails closed rather than borrowing an invented reserve. Server PROBE state must commit before a successful response, and FINISH must read/latch against the same serializable state. Preserve the fixed equal-cutoff fail-closed and unique-ordinal tie-break rules. |

### D7 sample-planning warning

The p/c pair above is a review target, not an evidence-derived service requirement. The independent unit must be approved before computing N; a reasonable candidate is a non-overlapping, freshly initialized complete run block with both endpoint processes and fault configuration reset, with randomized scenario order and an auditable reset record. The owner must decide whether that unit is genuinely independent for the intended population. If not, use a defensible cluster/dependence model or omit the statistical qualification. Do not treat packets, retries, or multiple operations from one run as independent blocks.

## Authorization boundary and next actions

1. The research/thesis owner reviews or changes the candidates above and records rationale, identity, time, and evidence references in the machine-readable intake. D1 must be confirmed first; D7 is conditional on that claim route.
2. Until those decisions are recorded and validated, keep production schemas/enums and `formalHostRunAllowed` unchanged/false. This note does not authorize server or Windows commands.
3. After owner review, update only versioned local candidates, prove their schema/identity consistency, and run local conformance tests. Separately obtain explicit human authorization and coordinate both hosts before any formal cross-host run.

The current status remains `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`. This recommendation does not change it.
