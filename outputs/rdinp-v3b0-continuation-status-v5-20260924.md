# RDINP V3-B0 continuation status v5

Date: 2026-09-24  
Status: local protocol candidate and socketless components; **unfrozen, not host-qualified, and no formal matrix authorized or run**.

## Current stage

The candidate is at offline software-model review. Candidate v8 defines the finalize-transfer wire shapes, B=2 burst-loss guarantee, bounded certificate transfer, resource/deadline accounting, and a 15-trial preregistration candidate. Socketless server request handling and client logical-response collection now pass the local suite. There is still no Windows client runner or Linux server runner in this review package, so these results are not a cross-host qualification.

## Completed locally

- Candidate plan SHA-256: a79e9d6dc736c3a4123b96b2e745b650f84d20447582dee0d7a6e90336c28f87.
- Canonical verifier rerun on local Python 3.14.4: valid=true, 10 vectors checked, largest payload 1,000 bytes, and plan/schema/wire-ledger digests matched. Earlier local runs on Python 3.11.0 and 3.13.9 produced the same canonical values.
- Full eight-module unittest run on local Python 3.13.9 / jsonschema 4.25.0: **69 passed, 0 failed** (26.197 seconds).
- Python 3.11.0 does not have jsonschema installed, so the full schema-dependent suite was not run there and no dependency was installed. The two pure loss/deadline and preregistration modules did run on Python 3.11.0: **16 passed, 0 failed**.
- Differential checks compare fast request and response validators against Draft 2020-12 schema decisions over valid branches and boundary mutations.
- The full socketless maximum-certificate flow passes: 65,536 bytes / 171 chunks; request loss word LDD and response loss word LDL; 1,188 transfer datagrams offered; all 198 logical operations complete on one delivered matching ACK copy; certificate reassembly is byte-identical. One local test execution took approximately 0.44 seconds; this is development smoke timing, not WCET.
- Contract correction retained: with B=2, each contiguous group of three copies guarantees at least one delivered datagram, not all three. A logical operation completes on one valid matching ACK; it does not wait for all physical ACK copies. A second application-level finalize-transfer resend group is not allowed; the separate clock-probe attempts remain unchanged.
- COMMIT_ACK does not echo count/transcript fields; correlation relies on exactly one COMMIT per transfer identity. The client collector test exercises this rule.
- No socket, network namespace, relay, tcpdump, server runner, or privileged command was used in this local software-model run.

## Revalidated V2 attempt-3 root cause

The downloaded partial-failure archive was re-read in place and independently hashed. Its application server and relay both report valid=true, three accepted trials, zero runtime errors, and zero process exit codes; the failure is the host evidence gate, not an application-level matrix failure. The 143,458-byte PCAP has 204 records and tcpdump reports 204 captured / 204 received by filter / 0 kernel drops. Manual decoding finds 198 unfragmented IPv4/UDP records and six initial fragments (MF=1, offset=0), with zero non-initial fragments.

The relay ledger ties those six first fragments to three 14,405–14,425-byte B0_FINALIZE_REQUEST payloads and three 2,940–2,970-byte B0_FINALIZE_ACK payloads. The strict parser rejects packet 52 as fragmented-ipv4. The archived runner used the udp port 46071 capture filter; libpcap's documented IPv4 port primitive matches only the first fragment or an unfragmented packet, explaining the missing non-initial fragments. This evidence directly motivates v3b2's per-sample messages, 384-byte raw certificate chunks, 1,000-byte application-payload ceiling, and no-fragment capture gate.

An evidence-first analysis bundle was created at analysis-output/rdinp-v3b0-attempt3-fragment-failure/. It contains analysis-report.md, a descriptive-only stats appendix, a figure catalog, and two rendered vector-PDF figures. The analysis is one-run forensic diagnosis: no inferential test or population-rate claim is made.

Downloadable forensic analysis archive: rdinp-v3b0-attempt3-fragment-analysis-20260924-v1.tar.gz, 31,420 bytes, SHA-256 9abb42b048e84a9064ad64983474c745d53a54c8998d5a6a94a9150ce99d6d6d; 5 entries and a verified matching sidecar.

## Current review-only package

- Archive: rdinp-v3b0-finalize-transfer-v3b2-cross-runtime-review-only-20260924-v8.tar.gz
- Size: 67,807 bytes
- SHA-256: 10ef2b6c7a07f340ce632dc626aa8cd7f1aaafed0dd85d9fcffc77b894ab4090
- Entries: 26 (24 listed source/test/document payloads, review guide v8, and candidate manifest v11).
- Archive verification on local Python 3.14: sidecar matches; 25 payloads match the manifest's exact sizes and SHA-256; no errors.
- Older v1-v7 archives and v4 status note remain preserved; v8 supersedes them for review.

## Remaining external and engineering gates

- Run the v8 review guide's canonical verifier and eight unittest modules on the server's Python 3.12.4, as the ordinary user; confirm the required Draft 2020-12 jsonschema dependency is already present. Do not install packages as part of this review.
- Review the actual Windows client/Linux server runner design. Neither runner is implemented in the v8 archive.
- Independently test the proposed fragment-inclusive capture filter against the server's installed tcpdump/libpcap and the synthetic SLL fixture; this is a tooling check, not a formal trial.
- Define and measure target processing time, path delay, and effective PMTU (at least 1,048 bytes at the IP layer for a 1,000-byte UDP application payload, before considering tunnel overhead). Local Python smoke timing cannot establish these bounds.
- Validate relay fault placement/scope, capture completeness, and end-to-end deadlines; freeze the preregistration only after these assumptions have evidence.
- A formal cross-host matrix and qualification report remain a separate, explicitly coordinated future step.

## Remote state

A read-only SSH probe from the local workstation previously returned Permission denied (publickey,password) before running a remote command. No v8 archive has been uploaded, and no server file or experiment state has been changed by this workstation.

## Next action

Transfer v8 and its .sha256 sidecar to a fresh server directory using the user's normal SFTP workflow. Follow the exact read-only commands in the v8 review guide. Stop if the checksum, Python version, canonical verifier, dependency, or any test fails. Do not run a matrix from this bundle.
