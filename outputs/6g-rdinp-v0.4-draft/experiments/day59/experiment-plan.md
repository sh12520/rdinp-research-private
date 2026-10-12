# Day59 experiment plan

## Matrix

```text
scenario  = {STABLE_FEASIBLE, STABLE_INFEASIBLE,
             EPOCH_BEFORE_RESERVE, EPOCH_AFTER_RESERVE}
replicate = {1,2,3}
total     = 12
```

## Evidence per trial

- `.meta.json` — preregistered scenario and oracle;
- `.client.jsonl` — sent messages, replay checks and client terminal record;
- `.server.jsonl` — resource-agent receive/send/decision events;
- `.ledger.jsonl` — reservation and commit side effects;
- `.resource-events.jsonl` — epoch and admission-capacity transitions;
- `.sqlite` — durable per-trial ledger;
- `.sqlite-snapshot.json` — final machine-readable ledger state;
- `.pcap`, `.tcpdump.log`, `.tc-stats.txt`, `.iptables-stats.txt`, `.conntrack.txt` — cross-layer evidence.

## Controls

- the output directory must be empty before the one-shot run;
- namespace names, address space and UDP ports are unique to Day59;
- the matrix stops on the first execution error and never reruns automatically;
- cleanup is namespace-scoped;
- evidence ownership is returned to the invoking ordinary user;
- validation never mutates raw trial evidence;
- validation and packaging use a writable archive path inside the project root.

## Claim boundary

The study validates deterministic resource semantics on one Ubuntu 18.04 / Linux 5.4 host with fixed five-millisecond one-way netem delay and no injected packet loss. It does not establish a distributional performance claim or a general result for heterogeneous 6G radio paths.
