# V3-B0 attempt 3 PCAP fragmentation failure — evidence analysis

Date: 2026-09-24  
Analysis type: forensic diagnosis of one archived run; not a treatment comparison and not a qualification result.

## Question

Why did the V3-B0 attempt 3 server and relay report successful completion while the host capture gate failed?

## Evidence inventory and integrity

Source archive: rdinp-v3b0-attempt3-pcap-fragment-failure-20260923.tar.gz  
Archive SHA-256: 1b129e33fa1d5d76ec7472d1f85729b3f8fa2468dcda8db03f4e4277df82d16c

The archive was read in place; it was not extracted or modified. Key member hashes:

| Member | Bytes | SHA-256 |
|---|---:|---|
| data/capture/qualification.pcap | 143,458 | 91ec021f5f9c54d55f028406d34c64a6d3ceffda2c2a11911c8567a61e6c76f6 |
| data/capture/capture-summary.json | 289 | 768e8026249252f57e75854299b9c5e4d25c009d79ba15b7c36e2db04b16a655 |
| data/capture/tcpdump.log | 169 | 7bee9330a843e9b0ade4fa04379f7c2e02a8049088a62b05277cd65d5bc12501 |
| data/relay/relay-ledger.jsonl | 294,643 | 5779b9725c88b258bc1c46bd624f2f34f4b7ae0f041a29d2582570ff08831d67 |
| data/relay/relay-summary.json | 1,329 | 0f09ad6ec5f41114b8e260ef66345775f2e3b73714fe1cbb5a3a1e141204ecdc |
| data/server/server-summary.json | 1,424 | 6ed78deea8f5e06faa9419edc5e1d79580ab5382800da5f8be333e6e7ddea76d |

## Findings

1. The application-level server and relay completed their work. The server summary says valid=true, trialsAccepted=3, matrixAckSeen=true, and no errors. The relay summary likewise says valid=true and no errors. Host metadata records serverExitCode=0 and relayExitCode=0.
2. The PCAP contains 204 records. tcpdump reports 204 captured, 204 received by filter, and 0 dropped by kernel. These counters show that tcpdump wrote every packet delivered to its filter; they do not establish that every IP fragment of each UDP datagram was selected by the filter.
3. Six of the 204 PCAP records are IPv4 first fragments: each has total IP length 1,500, MF=1, and fragment offset 0. The PCAP contains zero non-initial fragments. The remaining 198 records are unfragmented IPv4/UDP records.
4. The relay ledger identifies the six oversized application messages:

| Direction | Message | Trial | UDP application payload bytes | UDP length including header |
|---|---|---|---:|---:|
| Client to server | B0_FINALIZE_REQUEST | NO_LOSS-C1 | 14,405 | 14,413 |
| Client to server | B0_FINALIZE_REQUEST | RESPONSE_DROP_2-C2 | 14,421 | 14,429 |
| Client to server | B0_FINALIZE_REQUEST | B2_COMPOSED_WORST-C3 | 14,425 | 14,433 |
| Server to client | B0_FINALIZE_ACK | NO_LOSS-C1 | 2,940 | 2,948 |
| Server to client | B0_FINALIZE_ACK | RESPONSE_DROP_2-C2 | 2,964 | 2,972 |
| Server to client | B0_FINALIZE_ACK | B2_COMPOSED_WORST-C3 | 2,970 | 2,978 |

5. The fail-closed PCAP parser reports pcap-packet-52:fragmented-ipv4. It returns zero accepted records after rejecting that fragmented packet; the follow-on pcap-vs-captured and capture-empty errors are consequences of strict rejection, not evidence that the raw PCAP file is empty.
6. The server runner captured with the filter expression udp port 46071. The libpcap filter manual states that the IPv4 port primitive matches a packet only when it is the first fragment or is not fragmented. This explains why the capture contains the six UDP-bearing first fragments but no non-initial fragments. The archived packet records independently show that exact pattern. Source: [pcap-filter(7), port primitive](https://man7.org/linux/man-pages/man7/pcap-filter.7.html).

## Supported root cause

The legacy protocol placed all 25 clock samples in one B0_FINALIZE_REQUEST datagram (about 14.4 KB) and returned the candidate certificate in one B0_FINALIZE_ACK datagram (about 2.9 KB). Both exceeded the observed unfragmented IPv4/UDP application capacity of 1,472 bytes at a 1,500-byte IP packet size. The datagrams were fragmented; the application stack and relay reassembled/forwarded enough content for the server and client workflow to complete, while the port-based capture filter did not select non-initial fragments. The evidence validator then correctly failed closed on the first observed fragment.

Thus the incident is not “the matrix did not run” and not “tcpdump dropped packets.” It is an incompatibility between large single-datagram messages, a fragment-sensitive capture filter, and an evidence parser that requires complete, unfragmented UDP records. The counters captured=received and dropped=0 are compatible with this failure.

## What V3-B2 changes

- Replaces the single 25-sample finalize request with BEGIN, one bounded SAMPLE operation per sample, and COMMIT.
- Replaces the large certificate ACK with indexed certificate chunks, each carrying at most 384 raw certificate bytes.
- Caps every canonical UDP application payload at 1,000 bytes before send; any oversize object must fail closed.
- Requires the path PMTU to support the 1,000-byte UDP application payload plus conservative IP/UDP overhead, and requires capture validation to reject any IPv4 fragmentation or truncation.
- Keeps the formal capture gate strict: a successful application exchange is insufficient unless the PCAP, relay identities, and capture counters reconcile exactly.

The local V3-B2 schema, finite loss/deadline model, request adapter, response collector, and socketless maximum-certificate flow exercise these changes. They do not yet prove target PMTU, target-host WCET, actual Windows/Linux runner integration, or server tcpdump behavior.

## Decision

The diagnosis supports retaining the V3-B2 application-payload cap and chunked transfer in the candidate protocol. The candidate must not be frozen until the server has run the offline review suite and a separate tooling check verifies the target tcpdump/libpcap filter against a fragment fixture. The formal cross-host matrix remains unauthorized and unrun.
