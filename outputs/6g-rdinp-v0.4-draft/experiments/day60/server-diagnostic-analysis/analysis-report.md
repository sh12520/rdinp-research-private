# Day60 B2 server diagnostic analysis

## Decision

`DAY60_B2_SERVER_UDP_DIAGNOSTIC_PASS`

The user-reported server summary contains 72 observed trials, 72 valid trials and no invalid trial. This passes the application/resource host-qualification gate and authorizes implementation and preflight of the independent-process Linux namespace/tcpdump package.

It does not establish the Day60 kernel claim. `kernelExperimentRuns=0`, `pcapCaptured=null`, and `relayWireWeightTotal=648` is a userspace wire-shape prediction rather than captured packets.

## Primary findings

| Check | Result | Decision |
|---|---:|---|
| preregistered diagnostic trials | 72/72 valid | pass |
| terminal coverage | 36 bound-exceeded, 18 committed, 18 rejected | exact expected distribution |
| invalid trials | 0 | pass |
| maximum client elapsed time | 170.142707 ms | below every candidate deadline |
| minimum conservative deadline slack | 129.857293 ms | `300 - global maximum`; pass |
| maximum initial send jitter | 0.184702 ms | below 20 ms bound |
| send-jitter slack | 19.815298 ms | pass |
| predicted aggregate router records | 648 | matches oracle; not PCAP evidence |

The global maximum client elapsed time is below the smallest candidate deadline (`B=0`, 300 ms), so all candidate deadline classes have at least 129.857293 ms of slack in this diagnostic. This is a conservative statement because the summary does not identify which `B` produced the maximum.

The old timing contract remains rejected. Its analytical final-replay trajectory exceeds the old deadline by 70 ms for each `B`. The candidate deadline exceeds that trajectory by 140 ms for each `B`, and the server diagnostic independently reports every row valid.

## What changed

Before this run, the candidate could not be promoted because Windows real-UDP development runs passed only 71/72 trials. The Linux server run passed 72/72 with a substantially smaller maximum send jitter. The evidence supports treating the earlier failures as host-specific timing failures of the declared stage bound, while retaining them as valid counterexamples to cross-host portability.

The next package must preserve the candidate deadlines and must not tune them after kernel observations. It must verify actual namespace routing, calibrated kernel loss counters, uncapped tcpdump capture, exact per-trial PCAP records, SQLite side effects, terminal agreement, cleanup and evidence ownership.

## Evidence limits

This summary-only analysis has been superseded by `full-evidence-analysis-v1/`. The 362-file archive was downloaded, its archive and evidence-tree hashes were reproduced, all 72 SQLite ledgers passed integrity checks, and the source/plan identities and per-trial gates were independently rechecked.
