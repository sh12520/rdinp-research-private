# Day34 — ACCEPT_RECEIPT encoding, fragmentation and size gates

This study compares three ES256 bindings over the same signed logical receipt:

- JSON + detached JWS Compact;
- JSON + detached COSE_Sign1;
- compact deterministic CBOR map + raw detached COSE_Sign1.

It records 300 paired timing samples per binding, exact one-receipt and two-receipt proof sizes, fragment counts at 256/512/1024/1280-byte application payload budgets, and the conservative `fragments × (B+1)` transmission count for `B=2`.

The compact map is specified by `../../accept-receipt-compact.cddl`. Protocol, version and message type are fixed by the media type and reconstructed before signature verification; no authenticated logical field is removed.

Run:

```powershell
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day34\Test-ReceiptEncodingStudy.ps1'
```

Observed host timings are diagnostic distributions, not certified WCET. Fragment payload budgets exclude lower-layer headers, FEC and reassembly behavior.
