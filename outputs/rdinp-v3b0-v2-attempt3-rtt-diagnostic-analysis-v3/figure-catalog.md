# Figure catalog — V2 Attempt 3 RTT diagnostic

## Figure 1 — raw per-probe client RTT by scenario

- File: `figures/figure-01-probe-rtt-by-scenario.svg`
- Purpose: show sample-to-sample spread and whether the target-sequence retransmission visibly differs from the other completed probes.
- Data: 75 successful matched send/response pairs; 25 from each single-run scenario; keyed and checked against the client event ledger.
- Axes: x = planned sample sequence 1–25; y = client-monotonic elapsed time in milliseconds, linear 0–12 ms scale. Panels are NO_LOSS, RESPONSE_DROP_2, B2_COMPOSED_WORST.
- Caption: “Client-observed per-probe send-to-valid-response elapsed time for V2 Attempt 3. Each panel shows 25 samples from one scenario in one client run; markers indicate the successful transport attempt number. No error bars are shown because points are raw observations and there is one run per scenario. Overall qualification is invalid due to fragmented-PCAP evidence.”
- Observation: every point lies below 10.15 ms; the only successful attempts above 1 are the planned target sequence responses at attempts 3 and 9.
- Interpretation checklist: do not infer an 80-ms worst-case bound; do not treat 25 within-run points as 25 independent runs; the y-axis intentionally focuses on observed data and does not display the RTO threshold.

## Figure 2 — empirical CDF with deadline references

- File: `figures/figure-02-probe-rtt-ecdf.svg`
- Purpose: display the observed tail relative to the prospective 80-ms RTO and the 250-ms timeout actually used.
- Data: the same 75 matched pairs, shown as three scenario ECDFs; no smoothing or confidence bands.
- Axes: x = RTT in milliseconds on a logarithmic 1–300 ms axis; y = empirical cumulative proportion.
- Caption: “Descriptive empirical CDF of client-observed V2 Attempt 3 probe RTT samples (n=25 per scenario, one run per scenario). Vertical lines mark the 80-ms prospective candidate and 250-ms V2 timeout. Curves are not population estimates; no confidence bands are implied.”
- Observation: all three ECDFs reach 100% by the maximum observed sample (10.1497 ms), well before either reference line.
- Interpretation checklist: this supports only compatibility of observed samples; 80 ms was not the configured timeout; no tail guarantee, network-wide bound, or qualification follows.
