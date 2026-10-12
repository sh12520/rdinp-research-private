# Day60 B2 full-evidence analysis

## Decision

`DAY60_B2_DOWNLOADED_EVIDENCE_VALID`

The downloaded archive and all 72 trial directories pass independent integrity, identity, semantic, resource, timing and wire-shape checks. This completes the ordinary-user UDP/SQLite host-qualification gate and authorizes construction and preflight of the formal Linux namespace/tcpdump package.

## Evidence integrity

| Gate | Result |
|---|---:|
| archive SHA-256 | matched |
| archive entries | 440 |
| original evidence files | 362 |
| evidence-tree SHA-256 | matched |
| trial directories | 72 |
| required five-file trial sets | 72/72 |
| SQLite `PRAGMA integrity_check` | 72/72 |
| source and plan identities | matched |
| independent trial validation | 72/72 |

The archive SHA-256 is `b5b229d68d23f24475e21a1c846300933b0051e066cd5b365b50816b744baed3`. The recomputed relative-path evidence-tree SHA-256 is `272ef14451fc99b8007cdd01415935fad3faebc1eda83049536f20c365df368e`.

## Main results

| Measure | Result |
|---|---:|
| trials / valid | 72 / 72 |
| factor cells | 24, each with 3 repetitions |
| terminal distribution | 36 bound-exceeded, 18 committed, 18 rejected |
| resource states | 18 available, 18 confirmed, 9 expired, 27 rejected |
| injected initial drops | 108 |
| userspace relay wire weight | 648 |
| elapsed time, mean ± sample SD | 108.731206 ± 43.020600 ms |
| elapsed time, median | 120.091061 ms |
| elapsed time, range | 28.437752–170.142707 ms |
| deadline slack, mean ± sample SD | 241.268794 ± 17.578004 ms |
| minimum deadline slack | 223.259438 ms |
| maximum send jitter | 0.184702 ms |

The smallest per-trial slack belongs to `D60-COMP-B1-AFTER_RESERVE-REQUEST-IN_BOUND-R2`: it committed in 126.740562 ms against a 350 ms deadline. The slowest trial is `D60-COMP-B2-AFTER_RESERVE-REQUEST-B_PLUS_ONE-R3`: it failed closed in 170.142707 ms against a 400 ms deadline.

All 36 assumption-breach rows failed closed. All 18 in-bound `AFTER_RESERVE` rows committed exactly once. Nine response-loss B+1 rows expired and released their reservations exactly once. No row retained a tentative resource, no B+1 row committed, and all agreement-required decision digests matched.

## Interpretation

The Linux host satisfies the candidate application timing contract with substantial observed headroom for this deterministic diagnostic matrix. The old formula remains invalid because it omits sequential replay and commit exchanges. The result also supports the zero-write cached-replay change: the server completed all idempotent sequences without the Windows timing failures.

This is still a userspace loopback relay study. `relayWireWeight=648` confirms the predicted datagram shape but does not constitute PCAP evidence. The next experiment must preserve these semantics while replacing the relay with three Linux namespaces, calibrated `xt_limit` injection and uncapped tcpdump capture.

## Limits

The three repetitions per cell are operational repeatability observations on one host, not random draws from a population of 6G networks. No p-values or population confidence intervals are reported. The study does not cover independent physical clocks, host reboot recovery, signatures, dynamic discovery, multiple resource agents, arbitrary burst timing or physical-capacity failure after reservation.

