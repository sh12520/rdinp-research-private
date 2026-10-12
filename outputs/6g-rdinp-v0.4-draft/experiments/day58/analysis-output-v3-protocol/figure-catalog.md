# Figure catalog

## Figure 1 — Deterministic terminal boundary

- files: `figures/figure-01-semantic-boundary.svg` and `.png`;
- purpose: show whether every fixed B/direction/case cell produced the preregistered terminal across all three repetitions;
- data source: frozen `matrix-validation.json`;
- caption requirements: state 12 fixed cells, three repetitions, blue=`RESPONSE_ACCEPTED`, orange=`ASSUMPTION_BOUND_EXCEEDED`, and no inferential error bars;
- key observation: all 18 in-bound trials accept and all 18 B+1 trials terminate without false success;
- interpretation: the tested mechanism realizes both sides of the deterministic boundary;
- decision: promote the B/B+1 transport rule into the candidate protocol specification;
- caveat: this is one fixed host and parameter range.

## Figure 2 — Local timing utilization

- files: `figures/figure-02-local-timing.svg` and `.png`;
- purpose: determine whether local send and guard dispatch threaten the candidate 20 ms allowances;
- data source: per-trial terminal records;
- caption requirements: define each dot as one trial, state `n=36` and `n=18`, and explain that 100% is the failure threshold while the plotted range is 0–2%;
- key observation: maximum utilization is 1.794% for sends and 1.691% for negative-terminal guards;
- interpretation: local dispatch was not the limiting factor in this execution;
- decision: retain the candidate local bounds for the next resource-aware experiment;
- caveat: unloaded-host observations are not production WCET.

## Figure 3 — Exact PCAP oracle

- files: `figures/figure-03-exact-pcap-oracle.svg` and `.png`;
- purpose: compare observed packet records with the topology-derived preregistered count for every cell;
- data source: validation records and PCAP counts;
- caption requirements: bars are expected counts, dots are R1/R2/R3, total expected/observed is 180/180;
- key observation: every replicate dot coincides with its expected bar;
- interpretation: the intended loss condition has packet-level support rather than only application-level support;
- decision: accept all 36 cells as usable protocol evidence;
- caveat: the oracle is specific to the router `any` capture and this topology.

## Figure 4 — Accepted-response latency

- files: `figures/figure-04-response-latency.svg` and `.png`;
- purpose: compare final-send to matching-response latency against the 30 ms candidate response bound;
- data source: client send and matching-response timestamps for 18 accepted trials;
- caption requirements: state that points are fixed trials, the dashed line is 30 ms, blue/red encode loss direction, and no error bars imply no population inference;
- key observation: all values are below 30 ms; the first request trial is 20.762 ms while all later accepted trials are at most 11.265 ms;
- interpretation: the candidate response bound covers the observed cold-start-like first trial;
- decision: retain the 30 ms bound, but add a dedicated cold-start/load robustness study before claiming WCET;
- caveat: ARP was outside the UDP capture filter, so the cold-start mechanism is inferred rather than proved.

