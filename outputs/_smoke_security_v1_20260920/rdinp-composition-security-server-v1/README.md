# RDINP composition security server gate V1

This is an unprivileged, single-run package for Node.js 16+ and Python 3.6+.
It creates 14 fresh ES256 vectors, validates tamper/scope/nonce/key rejection,
checks the 1400-byte COSE UDP gate, records the expected JWS UDP exclusions,
then produces a local result archive.

It does not use sudo, network namespaces, sockets or network access.

See `SERVER-RUNBOOK.md` for the exact sequence.

