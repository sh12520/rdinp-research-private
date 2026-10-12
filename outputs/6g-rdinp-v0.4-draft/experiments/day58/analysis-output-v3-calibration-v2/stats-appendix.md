# Day58 v3 injector calibration v2 — statistical appendix

## Design and reporting rule

- fixed factors: `N={0,1,2,3}` and direction `{REQUEST,RESPONSE}`;
- fixed cells: 8;
- operational replicates: 3 per cell;
- total trials: 24;
- attempts per trial: 4;
- randomization: none;
- sampling frame: one Ubuntu 18.04 / Linux 5.4 server execution;
- primary criterion: exact equality with the deterministic oracle.

The three replicates are repeated mechanism checks, not independent draws from a population. Therefore p-values, population confidence intervals, ANOVA and standardized population effect sizes are not appropriate. Exact counts are the primary statistics.

## Gate results

| gate | pass count |
|---|---:|
| calibration plan | 1/1 |
| fully valid trials | 24/24 |
| exact DROP counter | 24/24 |
| exact server echo sequence | 24/24 |
| exact client response sequence | 24/24 |
| original capture gate | 24/24 |
| exact topology-derived PCAP count | 24/24 |

## Exact cell results

| N | direction | valid | DROP counters | server echo attempts | client response attempts | PCAP expected | PCAP observed |
|---:|---|---:|---|---|---|---:|---|
| 0 | REQUEST | 3/3 | 0,0,0 | 1,2,3,4 | 1,2,3,4 | 16 | 16,16,16 |
| 0 | RESPONSE | 3/3 | 0,0,0 | 1,2,3,4 | 1,2,3,4 | 16 | 16,16,16 |
| 1 | REQUEST | 3/3 | 1,1,1 | 2,3,4 | 2,3,4 | 13 | 13,13,13 |
| 1 | RESPONSE | 3/3 | 1,1,1 | 1,2,3,4 | 2,3,4 | 15 | 15,15,15 |
| 2 | REQUEST | 3/3 | 2,2,2 | 3,4 | 3,4 | 10 | 10,10,10 |
| 2 | RESPONSE | 3/3 | 2,2,2 | 1,2,3,4 | 3,4 | 14 | 14,14,14 |
| 3 | REQUEST | 3/3 | 3,3,3 | 4 | 4 | 7 | 7,7,7 |
| 3 | RESPONSE | 3/3 | 3,3,3 | 1,2,3,4 | 4 | 13 | 13,13,13 |

## Capture accounting

| quantity | value |
|---|---:|
| PCAP packet records | 312 |
| tcpdump captured | 312 |
| tcpdump received by filter | 313 |
| tcpdump dropped by kernel | 0 |
| trials with `received != captured` | 1/24 |

The sole difference is `V3CAL2-N0-REQUEST-R1` (`16/17/0`). Its exact topology-derived PCAP count and all cross-layer identities are complete. Because tcpdump's received counter is not itself a packet-level identity oracle, it is retained as a diagnostic and not substituted for PCAP contents.

## Effect magnitude and limitations

- exact-injection error: 0 packets in 24/24 trials;
- sequence error: 0 attempts in 24/24 trials;
- PCAP-count error: 0 records in 24/24 trials;
- kernel capture drop: 0/312 records;
- tcpdump accounting delta: +1 received record in one trial, 0 in 23 trials.

Limitations:

1. only one host, kernel, iptables version, topology and load condition were tested;
2. trial order was fixed and not randomized;
3. `N>3` and trials long enough for token refill were not tested;
4. no netfilter or libpcap tracepoint evidence was collected for the one accounting discrepancy;
5. this calibration validates the injector, not the negotiation protocol.

