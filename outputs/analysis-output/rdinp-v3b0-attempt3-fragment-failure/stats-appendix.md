# Statistics appendix — V3-B0 attempt 3 PCAP fragmentation diagnosis

## Analysis unit and scope

- Source: one archived host run, attempt ordinal 3.
- Trial-level message instances: three B0_FINALIZE_REQUEST payloads and three B0_FINALIZE_ACK payloads, one pair per registered scenario.
- These three scenarios are not independent repeated measurements of an identical condition. Treat the six sizes as exact forensic observations, not as a random sample.
- The question is a deterministic evidence-path diagnosis. No inferential test, confidence interval, p-value, or population effect size is appropriate or reported.

## Exact payload observations

All byte counts below come from the relay ledger. UDP length includes the 8-byte UDP header; application payload excludes it.

| Message type / direction | Trial | Application payload (B) | UDP length (B) | Ratio to 1,000-B V3-B2 cap |
|---|---|---:|---:|---:|
| B0_FINALIZE_REQUEST / client→server | NO_LOSS-C1 | 14,405 | 14,413 | 14.405× |
| B0_FINALIZE_REQUEST / client→server | RESPONSE_DROP_2-C2 | 14,421 | 14,429 | 14.421× |
| B0_FINALIZE_REQUEST / client→server | B2_COMPOSED_WORST-C3 | 14,425 | 14,433 | 14.425× |
| B0_FINALIZE_ACK / server→client | NO_LOSS-C1 | 2,940 | 2,948 | 2.940× |
| B0_FINALIZE_ACK / server→client | RESPONSE_DROP_2-C2 | 2,964 | 2,972 | 2.964× |
| B0_FINALIZE_ACK / server→client | B2_COMPOSED_WORST-C3 | 2,970 | 2,978 | 2.970× |

Descriptive summaries (n=3 message instances per type):

| Message type | Minimum (B) | Mean (B) | Maximum (B) |
|---|---:|---:|---:|
| B0_FINALIZE_REQUEST | 14,405 | 14,417 | 14,425 |
| B0_FINALIZE_ACK | 2,940 | 2,958 | 2,970 |

The means summarize these three different scenario messages; they are not estimates of a broader traffic distribution.

## Capture observations

| Evidence item | Observed value |
|---|---:|
| PCAP link type | Linux cooked v1 (SLL, link type 113) |
| PCAP file size | 143,458 B |
| Raw PCAP record count | 204 |
| Unfragmented IPv4/UDP records | 198 |
| Initial IPv4 fragments (MF=1, offset=0) | 6 |
| Non-initial IPv4 fragments (offset>0) | 0 |
| IP total length for each observed initial fragment | 1,500 B |
| tcpdump captured | 204 |
| tcpdump received by filter | 204 |
| tcpdump kernel drops | 0 |
| Strict parser accepted record count | 0 after rejecting packet 52 |
| Strict parser error | pcap-packet-52:fragmented-ipv4 |

The six first-fragment records are consistent with the six relay-ledger messages listed above. The BPF filter's port primitive explains why non-initial fragments are absent; this is not inferred from tcpdump counters alone.

## Statistical interpretation

Observation: every legacy finalize datagram was 2.94×–14.425× the V3-B2 1,000-byte application cap, and all six corresponding IP records observed in the PCAP were first fragments. Support: relay payload lengths, IPv4 fragment fields, parser error, and the documented pcap-filter port semantics agree. Boundary: one run with three different scenarios establishes the failure mechanism for this archived run, not the frequency of such failures across servers, networks, or operating systems. Decision: keep the bounded-message/chunked-transfer correction; do not claim PMTU, no-fragment behavior, or host WCET until measured on the target path.
