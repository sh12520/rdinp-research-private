# Day35 — finite replica-proof boundary grid

The study exhaustively enumerates 2,916 declared Profiles:

```text
3 transaction lengths × 3 kid lengths × 3 replica-ID lengths
× 3 quorum sizes × 4 fragment payloads × 3 burst-loss bounds × 3 encodings
```

For every Profile the executable proof-budget guard tests inclusive equality and seven one-unit-over-limit cases: receipt bytes, proof bytes, transaction-ID UTF-8 bytes, `kid` UTF-8 bytes, replica-ID UTF-8 bytes, one extra receipt and one extra fragment.

Run:

```powershell
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day35\Test-ProofBoundaryGrid.ps1'
```

This is complete only for the declared finite domain. It is not an inductive proof for arbitrary member counts, string lengths, encodings or wireless links.
