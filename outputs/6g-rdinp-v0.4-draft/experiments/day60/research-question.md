# Day60 research question

Under the frozen Day58 network contract and Day59 resource model, can two agents deterministically reach a resource-safe terminal result before a closed deadline when a single resource-epoch transition composes with bounded initial-burst request or response loss?

The question is split into two falsifiable regions:

1. **Declared assumption holds (`N <= B`)**: all parties that participate in the negotiation must agree on one terminal result and digest, resource side effects must occur exactly once, and completion must precede the deadline.
2. **Declared assumption is violated (`N = B + 1`)**: the client must fail closed by the deadline, no resource may remain tentatively reserved or become committed, and a server that never observed a request is not falsely required to report global agreement.

The independent variables are `B in {0,1,2}`, loss direction, resource-epoch change position and assumption case. The dependent variables are terminal state, semantic reason, resource side-effect sequence, agreement, timing, capture counters and exact wire shape.

Phase A freezes the matrix and oracle only. It makes no runtime claim.

