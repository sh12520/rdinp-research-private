# RDINP V3-B0 finalize-transfer v3b2 candidate consistency audit v1

Date: 2026-09-24

Status: local review note; no candidate artifacts were changed by this audit. Candidate v6 is not ready to freeze or use as a formal-run specification until the certificate-size / GET-phase mismatch below is resolved.

## Finding: certificate upper bound and GET-phase budget disagree

The candidate currently permits a certificate payload up to 65,536 bytes, uses 384 raw bytes per chunk, and allows `chunkCount` up to 171. The reference implementation computes the count as `ceil(payload_bytes / 384)`. The maximum wire vector itself exercises `chunkCount=171` and `chunkIndex=170`.

The preregistration and deadline model, however, budget only seven certificate GETs and seven chunk replies:

- successful transfer: 204 datagrams (6 BEGIN + 150 SAMPLE + 6 COMMIT + 21 GET + 21 CHUNK);
- certificate phase deadline: 800 ms;
- phase model uses maximum canonical payloads of 417 bytes per GET and 1,000 bytes per CHUNK, 48 bytes of IP/UDP overhead, one-way delay at most 100 ms, server batch WCET at most 100 ms, client work WCET at most 100 ms, 25 Mbit/s uplink and 10 Mbit/s downlink.

Re-evaluating the existing model function gives:

| Certificate chunks | GET-phase bound | 800 ms deadline | Successful transfer datagrams |
|---:|---:|---:|---:|
| 7 | 420.7312 ms | Pass; 379.2688 ms margin | 204 |
| 171 | 906.4336 ms | Fail by 106.4336 ms | 1,188 |

The 171-chunk bound includes all 513 GET copies and 513 CHUNK copies. Consequently, the current `expectedTransferDatagrams=204`, aggregate byte budget, expected PCAP totals, and phase proof are not valid for the full certificate size allowed by the Schema/reference implementation. This is an internal design inconsistency, not a failed server experiment.

## Candidate correction options

1. **Constrain this profile to at most seven chunks.** Set the transfer-profile certificate maximum to 2,688 bytes, enforce `chunkCount <= 7` in the protocol/schema/reference path, and make the exact expected certificate/chunk-count rule explicit in the preregistration and capture oracle. Keep the 800 ms GET phase. Validate that the actual report representation fits before freezing.

2. **Retain the 65,536-byte maximum.** Recompute the GET phase for 171 chunks and set a deadline with explicit margin (for example, 1,000 ms under the current assumptions); recompute transfer lease/slack, per-trial budgets, datagram and byte totals, loss-injection accounting, and PCAP expectations. Because a report may contain fewer than 171 chunks, preregister an exact deterministic formula binding observed `certificatePayloadBytes` / `chunkCount` to expected request, response, and capture counts, or define a fixed-length certificate representation. Do not keep the current fixed 204-datagram claim without such a rule.

Neither option is selected in this note. The choice affects the profile's accepted certificate size and experimental wire budget, so it must be reflected consistently across Schema, reference implementation, wire vectors, analyzer, plan builder, tests, manifest, and any future bundle.

## Verification record

- Local canonical runtime verifier, Python 3.13.9: valid; 10 vectors checked; maximum payload 1,000; plan SHA-256 `3ab3d743bd52252702eaffbe6b6bb4ad7f103eeb08d8038bd1f1d66a8fc2c4ac`.
- Local candidate test suite, Anaconda Python 3.13.9: 46 passed, 0 failed.
- Default Python 3.14.4 lacks `jsonschema`; its three Schema-dependent test modules could not import. No dependency was installed. This does not change the successful 3.13.9 test result.
- Review-only v1 archive SHA-256: `3d0279df5756f90159c96dfddaae3955a2d4fae19892b7aec135b86bd710f7f5`; its contents contain no UDP host runner, relay, namespace setup, or privileged command. This archive is not a frozen or formal-run package.
- No network sockets, server commands, privileged commands, or formal matrix were run.
