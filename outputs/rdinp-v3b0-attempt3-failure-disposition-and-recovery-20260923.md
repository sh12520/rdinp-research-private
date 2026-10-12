# RDINP V3-B0 Attempt 3 failure disposition and recovery

Date: 2026-09-23  
Disposition: preserve Attempt 3 as a failed end-to-end qualification run; do not repair or relabel its evidence.

## Decision

The client process completed successfully (`client-run.meta` records `clientExitCode=0`), its local summary is valid, and its 227-record event ledger and 3-record trial ledger pass their hash-chain and run-identity checks. The whole host qualification is nevertheless **invalid**: the capture summary is invalid, the strict PCAP decoder stops at the first fragmented IPv4 packet, and neither `HOST-SUCCESS` nor `HOST-FAILURE` is present in the archived host evidence. This is not a successful qualification and must not be promoted as one.

The immutable source failure archive is `outputs/rdinp-v3b0-attempt3-pcap-fragment-failure-20260923.tar.gz`, SHA-256 `1b129e33fa1d5d76ec7472d1f85729b3f8fa2468dcda8db03f4e4277df82d16c`. Detailed client RTT and packet/event correlation are in [the revised diagnostic bundle](rdinp-v3b0-v2-attempt3-rtt-diagnostic-analysis-v3/analysis-report.md) and its machine-readable `analysis-result.json`.

An independent read-only verifier reads the archive in place without extracting or changing it: `outputs/verify_rdinp_v3b0_attempt3_pcap_archive.py`. Its current result, `outputs/rdinp-v3b0-attempt3-pcap-fragment-archive-audit-v2-20260923.json`, matches the registered archive SHA-256 and passes 12/12 structural/cross-layer checks; the earlier v1 result is retained as history. It independently confirms 204 PCAP records; six first fragments at indexes 52, 53, 118, 119, 190, and 191; zero non-initial fragments; exact direction/UDP-payload-length matches between those six initial fragments and relay ingress records; tcpdump counters of 204/204/0; and the strict decoder's expected rejection at the first fragment. Under the explicit 1,500-byte MTU assumption, those datagrams require 38 total IP fragments, so at least 32 continuation fragments are absent from the capture. Both HOST-SUCCESS and HOST-FAILURE markers are absent, so the archived run has no qualified host terminal status.

## Evidence-backed failure chain

1. The client sent and received all three planned trial flows. Its 75 matched probe responses had a median client-observed RTT of 4.2609 ms, p95 of 7.31141 ms, and maximum of 10.1497 ms. These are descriptive within one run; the V2 client used 250-ms attempt timeouts, while 80 ms is only a prospective candidate.
2. Each trial also exchanged an oversized finalization request and acknowledgement. Client event-ledger application payload lengths were request/ACK = 14,405/2,940, 14,421/2,964, and 14,425/2,970 bytes.
3. The 204-record PCAP contains six IPv4 first fragments at indexes 52, 53, 118, 119, 190, and 191. Every one has IP total length 1,500 bytes, a 20-byte IPv4 header, `MF=1`, and fragment offset zero. The six UDP application-length fields match the client finalization event lengths in both directions and in order. No non-initial fragment record is present.
4. With a 1,500-byte MTU and 20-byte IPv4 header, the six datagrams require at least 38 fragments (requests: 10 each; ACKs: 2, 3, and 3). Only the six first fragments are in this PCAP, so at least 32 continuation fragments are missing. This count is a lower-bound calculation under that MTU/header assumption.
5. V2's decoder deliberately rejects any `MF=1` or nonzero fragment offset. The capture filter `udp port 46071` is consistent with non-initial fragments being omitted: those fragments do not contain UDP port fields. `204 captured / 204 received / 0 dropped` describes packets that passed that filter, not completeness of the original UDP datagrams.

The confirmed defect is therefore not that the probe RTTs crossed 80 ms. The V2 control messages exceeded the path MTU, while the strict evidence decoder required unfragmented UDP and the port filter did not preserve the full fragment sets. This is both an on-wire message-size problem and an evidence-capture incompatibility.

## Recovery direction

Do not retry the frozen V2 Attempt 3 package or alter its archive. The V3 design already has the relevant direction: send each bounded `B0_FINALIZE_SAMPLE` separately, use bounded `B0_TRANSFER_CHUNK` for candidate material, and keep every canonical UDP payload within the 1,000-byte cap. The current maximum-vector candidate is 842 bytes for SAMPLE and 972 bytes for TRANSFER_CHUNK; these are design/vector results, not production endpoint measurements.

For a new implementation, retain both protections:

- At every actual endpoint `sendto`, serialize with the frozen CJSON-1 implementation, assert the exact UTF-8 byte length is at most 1,000 before sending, and fail closed if it is not. Add boundary tests at 1,000 and 1,001 bytes.
- Make the host capture capable of detecting any IPv4 fragment (including non-initial fragments), then reject a formal run if any fragment, truncation, unexpected packet, or capture/process-lifecycle inconsistency occurs. Do not use successful userspace reassembly to waive the frozen no-IP-fragment gate.

## Remaining gates before any fresh host run

1. Resolve the existing freeze-blocker decisions for certificate activation/freshness, terminal semantics outside the B/RTO assumption, transfer TTL and deadline budgets, and lifecycle observation windows. Do not silently change frozen V3-B requirements.
2. Build an independent V3 endpoint package from the current interface draft. The fixed 24-type / 35-vector Python and PowerShell checks do not test a production endpoint.
3. Add endpoint tests for maximum serialized size, chunk count/length/hash, duplicate and out-of-order SAMPLE/CHUNK handling, idempotent ACKs, timeout/deadline boundaries, and fail-closed behavior. Exercise the actual serializer and actual `sendto` wrapper, not a copied size calculator.
4. Verify on the server's own Python runtime as an ordinary-user, non-experiment check. The portable checker package is `outputs/rdinp-v3b0-server-runtime-vector-check-20260923.tar.gz`, SHA-256 `7c9d34e4203d441edb01a1dd53e9a02f69ff46203c5c6363a6f50a4626c6afd3`. It passed locally under CPython 3.14.4 for the fixed 24-type / 35-vector set (maximum 972 bytes); the server's Python 3.6 runtime has not run it yet. This check cannot certify the endpoint or network path.
5. Only after the implementation, schemas, runtime length assertions, host capture lifecycle, and both endpoint preflights pass, coordinate a fresh Windows client plus server run with new evidence paths and a new run identity. Preserve the failed Attempt 3 files unchanged.
6. Validate and package exactly that fresh run once. Qualification requires complete, identity-matched client/server/relay/capture evidence and an explicit `HOST-SUCCESS`; component summaries or tcpdump counters alone are insufficient.

## Scope and provenance

This disposition was produced from local preserved artifacts only. No server commands, `sudo`, sockets, experiment scripts, validators, or retries were run while producing it. The failed archive and V2 source package were not modified. The analysis makes no claim that a V3 endpoint or a new host run has passed.
