# V2 Attempt 3 RTT diagnostic analysis

Status: descriptive diagnosis only. This is not an accepted qualification result and does not validate the prospective 80-ms RTO.

## Question and evidence unit

Question: what client-observed probe request-send to valid-response elapsed times appear in the preserved V2 Attempt 3, and what do they say descriptively about the candidate 80-ms freshness-critical RTO?

The unit is one matched `CLIENT_PROBE_SEND` / `CLIENT_PROBE_RESPONSE`, joined by `(trialId, sequence, attempt)` and timed using client-local monotonic timestamps. This is an application round-trip sample, not one-way delay.

## Evidence integrity and boundary

- Client summary: valid, no client-side errors; the `CLIENT: COMPLETE` marker is present; `client-run.meta` records exit code 0 and matches the bundle manifest hash; 3 trials, 75 matched responses, 85 sends. Event hash chain: 227 records, valid. Trial hash chain: 3 records, valid; all records match the summary run ID.
- Overall qualification: **invalid**. The preserved host archive reports `captureSummary.valid=false`, `pcap-packet-52:fragmented-ipv4`, no `HOST-SUCCESS`, and only client/server/relay component validity. `tcpdump` counted 204 packets, but the PCAP parser rejected the capture; the zero-drop counter does not repair that evidence gap.
- Root-cause evidence: client finalization request/ACK payload sizes are 14,405/2,940 bytes, 14,421/2,964 bytes, and 14,425/2,970 bytes by trial; the six captured first-fragment UDP payload lengths match those event-ledger byte counts exactly. Each captured first fragment has IPv4 total length 1,500, a 20-byte IPv4 header, MF=1 and offset=0. At 1,500-byte MTU, those six datagrams require at least 38 IP fragments total (requests: 10 each; ACKs: 2, 3 and 3); only the six first fragments appear in this PCAP, so at least 32 non-initial fragments are absent. The strict V2 parser rejects fragments; the capture filter is `udp port 46071`, consistent with non-initial fragments—which lack a UDP port header—not being available for reassembly. This is an instrumentation/oversized-control-datagram failure, not evidence that probe RTTs exceeded their candidate threshold.
- Evidence class: cross-host application gateway. It is not kernel-loss, arbitrary wireless-path, or 6G radio qualification.
- V2's configured per-attempt timeout was 250 ms. The 80-ms value is a prospective V3 candidate and was not exercised by this run.

## Observation

Across 75 matched client samples, median RTT was **4.261 ms** (IQR **3.678–4.951 ms**), mean **4.627 ms** (within-run sample SD **1.371 ms**), p95 **7.311 ms**, and maximum **10.150 ms**. No recorded successful sample exceeded 80 ms or 250 ms. The maximum observed value leaves 69.850 ms below the proposed 80-ms threshold in this single run.

The no-loss, two-response-drop, and composed-B2 trials each provide 25 completed samples. In the composed-B2 trial the successful response for the preselected target sequence arrived on attempt 9; this demonstrates that the client run completed that planned attempt pattern, not that its host capture qualified.

## Interpretation and decision

The observed client RTTs are compatible with an 80-ms candidate on this one execution. They do **not** establish an 80-ms upper bound: there is one run, samples share a host/run and are correlated, the tested timeout was 250 ms, and the overall capture failed. No confidence interval, p-value, or between-run effect size is justified. Keep 80 ms as an unqualified design candidate; qualify it only after a valid, instrumented implementation run with repetitions and measured scheduling/queueing margins.

## Figures

- Figure 1 shows every successful sample by scenario and sequence; no error bars are used because these are raw observations from one run.
- Figure 2 shows descriptive empirical CDFs against the 80-ms candidate and 250-ms tested timeout. It is not an estimate of a population distribution.

See `stats-appendix.md` and `figure-catalog.md` for exact statistics, input hashes, captions, interpretation limits, and reproducibility details.
