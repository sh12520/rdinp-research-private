# Figure catalog

## Figure 1 — Exact PCAP record counts

- files: `figures/figure-01-exact-pcap-counts.svg` and `.png`;
- question: did each direction and `N` produce the router packet count implied by ingress/egress observation and exact dropping?;
- reading: all three replicate points overlap the expected line for every cell;
- implication: all 24 captures are complete under the topology-derived oracle.

## Figure 2 — Trial gate matrix

- files: `figures/figure-02-trial-gates.svg` and `.png`;
- question: did each of the 24 fixed trials pass?;
- reading: every cell and replicate is `PASS`;
- implication: the calibrated `xt_limit` mechanism is authorized for the separate v3 protocol matrix.

## Figure 3 — Tcpdump accounting delta

- files: `figures/figure-03-capture-accounting.svg` and `.png`;
- question: where does `received by filter` differ from `captured`?;
- reading: the delta is zero in 23 trials and +1 in `V3CAL2-N0-REQUEST-R1`;
- implication: retain this counter as a diagnostic, but gate cross-layer completeness on exact PCAP records, captured records, identities and zero kernel drops.
