# Day59 resource state-machine freeze

Status: preregistered design executed once on 2026-09-17 and validated on 2026-09-18. All 12 trials passed the frozen gate. The original design remains below; the post-run decision is recorded at the end.

## Fixed resource values

```text
requested             = {cpuMilli: 3000, bandwidthKbps: 12000}
feasibleCapacity      = {cpuMilli: 4000, bandwidthKbps: 20000}
infeasibleAdmission   = {cpuMilli: 2000, bandwidthKbps: 10000}
reservationWindow     = 1000 ms
decisionDeadline      = client start + 2000 ms
```

## Fixed scenarios

| scenario | resource transition | required terminal | required reason |
|---|---|---|---|
| `STABLE_FEASIBLE` | none; epoch 1 feasible | `RESOURCE_COMMITTED` | `COMMIT_APPLIED` |
| `STABLE_INFEASIBLE` | none; epoch 1 infeasible | `RESOURCE_REJECTED` | `INSUFFICIENT_RESOURCES` |
| `EPOCH_BEFORE_RESERVE` | epoch 2 becomes infeasible before the atomic feasibility check | `RESOURCE_REJECTED` | `RESOURCE_EPOCH_CHANGED_INFEASIBLE` |
| `EPOCH_AFTER_RESERVE` | reserve at epoch 1; epoch 2 closes new admission before commit | `RESOURCE_COMMITTED` | `COMMIT_APPLIED` |

Each scenario has replicates R1–R3. The client deliberately sends each `INTENT_REQUEST` twice. For committed scenarios it also sends each `COMMIT_REQUEST` twice. Replays must return byte-equivalent decision content and must not repeat ledger side effects.

## Resource-agent states

```text
AVAILABLE -> REJECTED
AVAILABLE -> RESERVED -> CONFIRMED
AVAILABLE -> RESERVED -> REVOKE_PENDING -> CONFIRMED
AVAILABLE -> RESERVED -> REVOKE_PENDING -> REJECTED (expiry; not exercised in baseline)
```

The epoch-2 update in `EPOCH_AFTER_RESERVE` is non-retroactive: it changes new-admission capacity, while `protectedCapacity` continues to cover the existing reservation. A hard physical-capacity loss that invalidates existing commitments is outside this baseline.

## Wire oracle

Tcpdump observes both router interfaces on Linux `any`, so each forwarded UDP datagram produces two records.

```text
committed scenario:
  2 INTENT_REQUEST + 2 RESOURCE_OFFER
  + 2 COMMIT_REQUEST + 2 TERMINAL_RECEIPT
  = 8 datagrams = 16 PCAP records

rejected scenario:
  2 INTENT_REQUEST + 2 RESOURCE_REJECT
  = 4 datagrams = 8 PCAP records
```

The full matrix oracle is `3 × (16 + 8 + 8 + 16) = 144` PCAP records.

## Authorization gate

Day59 passes only if all 12 trials satisfy the frozen semantic outcome, exact event and message shape, resource feasibility, no-oversell, idempotent replay, terminal/digest agreement, zero orphan reservations, deadline termination, exact PCAP count and zero kernel capture drops.

## Post-run decision

- 12/12 trials were valid and every semantic outcome matched the frozen oracle;
- stable-feasible and epoch-after-reserve produced 6/6 `RESOURCE_COMMITTED` outcomes;
- stable-infeasible and epoch-before-reserve produced 6/6 `RESOURCE_REJECTED` outcomes;
- all 12 intent replay checks and all 6 applicable commit replay checks returned byte-equivalent decisions;
- intent side effects occurred exactly once per trial and commit side effects exactly once per committed trial;
- all final snapshots had zero tentative resources and no orphan reservation;
- client/server terminal state and decision digest agreed in every trial;
- PCAP records were exactly 144/144, with 144 captured, 144 received and zero kernel drops;
- maximum terminal latency was 118.255127 ms and minimum deadline slack was 1881.744873 ms.

Decision: `DAY59_RESOURCE_SEMANTICS_PASS` for the tested execution domain. The evidence supports the resource state machine without injected packet loss; it does not yet establish its composition with Day58 bounded-loss behavior.
