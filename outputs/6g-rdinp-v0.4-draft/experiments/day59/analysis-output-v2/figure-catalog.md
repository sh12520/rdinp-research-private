# Day59 figure catalog

## Figure 1 — `figure-01-semantic-matrix.svg`

- **Purpose:** show whether every preregistered resource scenario and replicate reached its required terminal state.
- **Data:** 12 validated trial records.
- **Observation:** all three stable-feasible and epoch-after-reserve trials committed; all three stable-infeasible and epoch-before-reserve trials rejected.
- **Implication:** the epoch position changes the semantic outcome exactly as specified, without cross-replicate disagreement.
- **Caveat:** cells show deterministic oracle agreement, not an estimated success probability.

## Figure 2 — `figure-02-terminal-latency.svg`

- **Purpose:** display end-to-end termination time and operational variability by scenario.
- **Data:** client monotonic timestamps, n=3 per scenario.
- **Observation:** every run terminated far before the two-second deadline; means and individual points are both shown.
- **Implication:** the current deadline is feasible on the tested host and can be composed with the next loss experiment.
- **Caveat:** no population CI or significance marker is shown because the repeats are not independent population samples.

## Figure 3 — `figure-03-pcap-oracle.svg`

- **Purpose:** verify that application results are backed by the exact topology-derived wire record count.
- **Data:** per-trial metadata, PCAP parser and tcpdump counters.
- **Observation:** every observed point lies on its expected bar; aggregate 144/144, zero kernel drops.
- **Implication:** semantic conclusions are supported by complete cross-layer evidence rather than logs alone.
- **Caveat:** exact counts depend on the frozen router `any` capture topology.

## Figure 4 — `figure-04-resource-accounting.svg`

- **Purpose:** show final committed allocation relative to capacity that protects existing reservations.
- **Data:** final SQLite snapshots.
- **Observation:** committed scenarios finish at 75% protected CPU and 60% protected bandwidth; rejected scenarios finish at zero; all tentative allocations are zero.
- **Implication:** epoch-after-reserve preserves a feasible isolated reservation without leaving an orphan hold.
- **Caveat:** the epoch-2 update is non-retroactive admission change, not physical loss of guaranteed capacity.
