# Statistics appendix — V2 Attempt 3 RTT diagnostic

## Metric and comparison question

- Metric: `clientReceiveMonotonicNs - clientSendMonotonicNs`, in milliseconds.
- Lower is faster; this metric is client-observed application round-trip elapsed time, not one-way network delay.
- Unit: each successful matched probe attempt. Grouping is by the three planned scenario/trials.
- Observations: n=75 matched sends/responses (25 per scenario), all from one Attempt Ordinal 3 client run. Independent run count: **1**.
- Comparison question: descriptive threshold check against prospective 80-ms RTO and the actually configured V2 250-ms attempt timeout; no treatment-effect comparison.
- Quantiles use Hyndman–Fan Type 7 linear interpolation. SD is sample SD among within-run observations and is descriptive only.

## Descriptive table

| Scenario | n | Mean ± sample SD (ms) | Median [Q1, Q3] (ms) | p95 (ms) | Max (ms) | >80 ms | >250 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| NO_LOSS | 25 | 4.780 ± 1.881 | 4.321 [3.641, 4.556] | 9.200 | 10.150 | 0 | 0 |
| RESPONSE_DROP_2 | 25 | 4.511 ± 1.125 | 4.180 [3.623, 5.255] | 6.847 | 7.125 | 0 | 0 |
| B2_COMPOSED_WORST | 25 | 4.589 ± 0.974 | 4.223 [3.989, 4.740] | 6.357 | 7.747 | 0 | 0 |
| **All scenarios** | 75 | 4.627 ± 1.371 | 4.261 [3.678, 4.951] | 7.311 | 10.150 | 0 | 0 |

Attempt distribution among the 75 successful responses: attempt 1 = 73; attempt 3 = 1; attempt 9 = 1. The planned client sends totaled 85; 10 attempts timed out before a valid response, corresponding to injected application-relay losses in the two loss trials. Scenario-specific sends/responses/timeouts and exact nanosecond summaries are in `analysis-result.json`.

## Assumptions and inference gate

No normality, equal-variance, or significance tests were run. Such tests would not answer the threshold-qualification question and the 75 observations are clustered within a single execution. There are no independent repeated runs for a confidence interval over run-level performance, no paired baseline, and no valid whole-run capture. Therefore no CI, p-value, effect size, or generalization claim is reported.

## Evidence integrity and failure boundary

Client event and trial hash chains match their summary heads and every event/trial run ID matches the client summary. The bundle contains a `CLIENT: COMPLETE` marker and `client-run.meta` records exit code 0 with the matching manifest hash. The end-to-end host archive has `captureSummary.valid=false`: the capture validator reports an IPv4-fragment error, and no `HOST-SUCCESS` marker exists. The six captured first fragments exactly match the three client finalization request/ACK payload sizes, but the full datagrams are absent from this PCAP. Raw tcpdump's 204 captured / 204 received / 0 dropped counters do not establish that the PCAP contains complete, parseable datagrams. The host archive SHA-256 and all input hashes are in `analysis-result.json`.

The three `B0_FINALIZE_REQUEST` datagrams are 14,405–14,425 application bytes, and the three `B0_FINALIZE_ACK` datagrams are 2,940–2,970 bytes. With the observed 1,500-byte IPv4 fragment size and 20-byte headers, the datagrams require at least 38 IP fragments total: 10 per request, and 2/3/3 per ACK. The filtered PCAP contains six first fragments only, leaving at least 32 non-initial fragments absent. This is consistent with the `udp port 46071` capture filter omitting non-initial fragments, which carry no UDP ports. The V3 draft's bounded SAMPLE/CHUNK transfers are the protocol-level remedy to validate: every `sendto` must stay within the frozen 1,000-byte application payload limit; this report does not assert that a V3 implementation or host run has passed.

## Decision relevance

Observed max 10.150 ms is below 80 ms in this one client run, while V2 used a 250-ms timeout. This is a compatibility observation, not a qualified bound. Before freezing the candidate RTO, obtain valid host capture, several independent runs, timing instrumentation for scheduler/queueing, and production endpoint deadline behavior.
