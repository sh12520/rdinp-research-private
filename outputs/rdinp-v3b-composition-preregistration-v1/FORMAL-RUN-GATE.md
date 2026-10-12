# Formal-run authorization gate

`formalRunAuthorized=false` is intentional. A formal runner must not be added or
executed until all items below are independently reviewed and frozen.

## V3-B0 clock dependency

- certificate schema implemented and validated;
- issue/expiry anchors for both monotonic clocks;
- client/server boot identities and challenge nonce;
- drift propagation recomputed at consumption time;
- wall-clock step and reboot rejection tests;
- at least issue, mid-validity, pre-expiry and post-expiry consumption cases;
- output explicitly reports `formalQualification=true` only after its own
  preregistered qualification matrix passes.

## Cross-host kernel topology dependency

- exact interface and namespace diagram;
- no modification of the SSH control path;
- deterministic direction/operation/attempt selector;
- dry-run cleanup and namespace collision gate;
- packet identity visible in PCAP payload;
- tcpdump capture/received/drop counters;
- tc/netfilter counters matching the frozen plan;
- ordinary-user ownership handoff for evidence.

## Runtime dependency

- bounded RPC module with 9 attempts per critical round trip;
- server-only monotonic lease enforcement;
- semantic digest stable across attempts;
- SQLite FULL-synchronous resource ledger;
- hash-chain evidence ledgers;
- abort and partial-failure archive paths;
- one-run guard and first-eligible-run selection rule.

## Validator dependency

- exact 36-trial multiset;
- source/plan/certificate/run identity;
- adjacent payload SHA continuity;
- exact wire shape and fault activation;
- PCAP and kernel counter agreement;
- terminal, decision digest and resource-effect gates;
- release-deadline and SQLite integrity checks;
- archive member set equals the declared package/evidence set;
- `__pycache__` and `.pyc` excluded.

