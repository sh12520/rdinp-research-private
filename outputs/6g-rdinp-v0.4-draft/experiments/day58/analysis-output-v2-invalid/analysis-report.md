# Day58 v2 strict evidence analysis

## Analysis question

Does the single preregistered 36-trial Day58 v2 execution support the intended B/B+1 negotiation boundary, and are the nine original validation failures attributable to the protocol, the experiment mechanism, or the validator?

The unit of analysis is one fixed trial. The matrix contains 12 fixed cells and three deterministic operational replicates per cell. It is a mechanism-verification study, not a randomized population sample.

## Evidence integrity

- downloaded archive: 46,998 bytes;
- archive SHA-256: `b9c37f96979167820f771f6cbe6c93ee86942c5548502cf5ae93497892fa835c`;
- raw evidence: 289 files (`36 × 8` per-trial files plus `matrix-plan.tsv`);
- canonical Linux evidence digest: `bfb480fd37b7f5c837ddc665f0a04e63bf1a7e768bf077d90c1dee8462acc476`;
- package manifest: 21/21 files valid;
- matrix completeness: 36 expected, 36 observed.

The extracted evidence directory was not edited. Offline revalidation imported the frozen validator and replaced only its tcpdump counter parser in memory.

## Primary findings

### 1. Three failures were validator false negatives

The three `B=0 / REQUEST / B_PLUS_ONE` trials contain valid one-packet captures. Tcpdump correctly wrote `1 packet captured` and `1 packet received by filter`, while the original parser accepted only the plural word `packets`.

Changing the parser expression from `packets` to `packets?` removes all errors for these three trials. Their outcomes, exact DROP counters, PCAP identities and terminal behavior already matched the preregistered oracle.

### 2. Six failures were invalid fault-injection trials

All six `REQUEST / IN_BOUND / B∈{1,2}` trials dropped one packet more than preregistered:

| B | trials | expected drops | observed drops | expected semantic outcome | observed outcome |
|---:|---:|---:|---:|---|---|
| 1 | 3 | 1 | 2 | `RESPONSE_ACCEPTED` | `ASSUMPTION_BOUND_EXCEEDED` |
| 2 | 3 | 2 | 3 | `RESPONSE_ACCEPTED` | `ASSUMPTION_BOUND_EXCEEDED` |

The server logged no echo in these trials because every transmitted request, including attempt `B+1`, was dropped. The evidence establishes that the `connbytes` injector did not realize the preregistered condition. The more specific explanation—that a dropped original-direction packet did not advance the counter used by the next match—is strongly supported by the repeated pattern but remains an internal-kernel inference because no netfilter tracepoint evidence was collected.

These six trials are not protocol failures: the tested network condition was `B+1` losses, not the intended `B` losses.

### 3. Thirty trials remain usable under their intended conditions

After correcting only tcpdump grammar:

| gate | pass count |
|---|---:|
| preregistered matrix plan | 1/1 |
| cross-layer identity and capture | 36/36 |
| exact attempt count | 36/36 |
| local timing diagnostics | 36/36 |
| exact fault activation | 30/36 |
| semantic oracle | 30/36 |
| fully valid trials | 30/36 |

All 30 trials in which the intended loss condition was actually realized produced the expected terminal outcome. This is supportive evidence for the protocol mechanism over those tested cells, but it is not a complete Day58 pass because six preregistered cells lack valid measurements.

### 4. Capture and local scheduling were not limiting factors

- PCAP packets: 162;
- tcpdump captured/received/dropped: 162/162/0;
- send jitter: 0.0942 ± 0.0376 ms, maximum 0.157764 ms (`n=36`);
- negative-terminal guard jitter: 0.1234 ± 0.0289 ms, maximum 0.170066 ms (`n=24`);
- candidate local bound: 20 ms.

The maximum send and guard observations consumed 0.789% and 0.850% of their respective 20 ms candidate bounds. These values characterize this unloaded server experiment only; they do not establish production WCET.

## Decision

Day58 v2 is classified as **incomplete because of an injector calibration defect**, not as a protocol rejection.

The next experiment version must not reuse `connbytes` as the exact first-N request-drop primitive. The selected v3 candidate is a short-duration `xt_limit` token bucket: a freshly created per-trial rule with `--limit 1/day --limit-burst N` should match the first `N` packets and then stop matching during the sub-second trial. This mechanism must pass an independent request/response injector calibration matrix before any new protocol matrix is authorized.

## Claim boundary

Supported now: in 30 correctly injected trials, attempts, identities, captures, timing diagnostics and semantic outcomes matched the preregistered oracle.

Not supported now: a complete 36/36 B/B+1 boundary claim, arbitrary-B behavior, loaded-host determinism, physical-radio behavior, production WCET, or a causal claim about netfilter internals.
