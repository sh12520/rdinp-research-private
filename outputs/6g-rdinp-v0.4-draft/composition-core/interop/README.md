# Cross-runtime interface and A2A mapping check

Two independent adapters consume different normative artifacts:

- Python reads `interface-matrix.csv`;
- Node.js reads `rdinp-composition.openapi.yaml`.

They independently map all four terminal states to A2A lifecycle state,
resource disposition, recovery requirement and terminal retrieval operation.
The oracle also prevents assumption-bound termination from becoming a resource
rejection.

Run `python test_cross_runtime.py`.

