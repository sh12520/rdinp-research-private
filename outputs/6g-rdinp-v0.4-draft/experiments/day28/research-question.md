# Day28 research question lock

## Question

Can independent resource agents reach one deadline-bounded bundle decision after coordinator failure without either blocking prepared resources or allowing unilateral timeout abort to conflict with a durable commit?

## Candidate mechanism

Deadline-Bounded Certified 2PC (DB-C2PC):

1. pin `bundleDigest`, participant set, coordinator epoch, `decisionBy` and `terminalGuard`;
2. participants return signed PREPARED/NO votes and never unilaterally convert PREPARED to ABORTED;
3. a linearizable durable decision log accepts at most one COMMIT/ABORT certificate;
4. after `decisionBy`, a bounded recovery authority persists ABORT if and only if no decision exists;
5. a durable COMMIT certificate is replayed after coordinator failure;
6. deterministic admission uses `C_recovery + H_X_secure`; insufficient budget rejects before PREPARE.

## Comparison

- classic 2PC without a deadline-aware recovery contract;
- local-timeout abort layered on 2PC;
- DB-C2PC.

## Claim boundary

The candidate is deterministic only under bounded crash recovery, a linearizable durable decision log, bounded wireless delivery/processing, bounded clocks and authenticated certificates. It does not claim non-blocking progress under an unbounded partition or permanent loss of the decision authority.
