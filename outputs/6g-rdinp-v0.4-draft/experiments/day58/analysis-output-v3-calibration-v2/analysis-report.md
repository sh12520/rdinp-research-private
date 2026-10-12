# Day58 v3 injector calibration v2 — strict evidence analysis

## Analysis question

Does the calibrated `xt_limit` rule realize an exact initial burst of `N={0,1,2,3}` dropped UDP datagrams in both REQUEST and RESPONSE directions, with repeatable application semantics and a complete cross-layer capture?

The unit of analysis is one fixed calibration trial. The design contains eight fixed cells and three operational replicates per cell. It is a deterministic mechanism-verification study, not a randomized population sample.

## Evidence integrity

- downloaded result archive: 17,964 bytes;
- archive SHA-256: `cc733a1b87b8ad0714c8ac8dc3ff10f5e31d26e8f1eaf2b9299d882fead0431b`;
- frozen validation JSON SHA-256: `46785076baa3fc15ac125bb1fc8a092160c5ede2cfb2f6008fe15271a18758e8`;
- raw calibration evidence: 193 files (`24 × 8` per-trial files plus `calibration-plan.tsv`);
- matrix completeness: 24 expected, 24 observed;
- original validator result: `valid=true`, `errors=[]`.

The downloaded archive and extracted raw evidence were not modified. The additional analysis recomputes topology-derived packet-count expectations from the frozen JSON; it does not alter any trial oracle or raw record.

## Primary findings

### 1. The replacement injector is exact and repeatable

All 24 trials passed. In every cell and replicate:

- the iptables DROP counter equals the programmed `N`;
- REQUEST loss suppresses exactly attempts `1..N` before the server;
- RESPONSE loss lets the server echo attempts `1..4` but suppresses exactly client responses `1..N`;
- client responses are exactly attempts `N+1..4`;
- all PCAP payload identities match the trial ID;
- tcpdump reports zero kernel drops.

This removes the Day58 v2 `connbytes` calibration defect for the tested `N={0,1,2,3}` range on this host.

### 2. Every PCAP contains the exact topology-derived record count

Tcpdump ran on the router namespace's Linux `any` interface. A forwarded datagram therefore appears once on router ingress and once on router egress, while a datagram dropped in the router appears only on ingress.

For four calibration attempts, the preregisterable packet-count oracle is:

```text
REQUEST loss:  N + 4*(4-N) = 16 - 3N
RESPONSE loss: 2*4 + N + 2*(4-N) = 16 - N
```

All 24 PCAPs match these formulas exactly. Observed counts per replicate are:

| N | REQUEST expected/observed | RESPONSE expected/observed |
|---:|---:|---:|
| 0 | 16 / 16,16,16 | 16 / 16,16,16 |
| 1 | 13 / 13,13,13 | 15 / 15,15,15 |
| 2 | 10 / 10,10,10 | 14 / 14,14,14 |
| 3 | 7 / 7,7,7 | 13 / 13,13,13 |

Across the matrix, PCAP records and tcpdump captured records are both 312.

### 3. The 313-versus-312 tcpdump count is a non-blocking accounting discrepancy

Only `V3CAL2-N0-REQUEST-R1` reports `16 captured / 17 received by filter / 0 dropped`; the other 23 trials report equality. That anomalous PCAP still has the exact 16 expected router records, four records for each attempt, correct payload identities, complete client/server sequences and zero kernel drops.

The evidence therefore does **not** show a missing experimental datagram. It shows one tcpdump/libpcap accounting difference at shutdown. Its exact cause is not identifiable from this evidence alone, so it is retained as a diagnostic rather than described as a proven drain race or silently discarded.

For the v3 protocol runner, capture completion should be based on an exact per-cell PCAP record oracle rather than file-size stability. `received by filter` remains reported, but the gating conditions should be `PCAP records = captured = expected`, correct trial identities, and `kernel dropped = 0`.

## Decision

Classification: **CALIBRATION PASS — v3 protocol matrix authorized**.

The calibrated mechanism may now be used in one new, preregistered 36-trial B/B+1 protocol matrix. This decision does not retroactively repair the six invalid Day58 v2 cells; they remain preserved as invalid injector trials.

## Claim boundary

Supported now: on this Ubuntu 18.04 / Linux 5.4 host, a freshly created `xt_limit --limit 1/hour --limit-burst N` rule produced exactly the first `N` drops for `N=0..3`, in both directions, across three operational repetitions, with exact application sequences and exact PCAP record counts.

Not supported now: RDINP protocol correctness, arbitrary `N`, token-bucket behavior across long trials, loaded-host determinism, another kernel/iptables implementation, physical-radio behavior, or production WCET.

