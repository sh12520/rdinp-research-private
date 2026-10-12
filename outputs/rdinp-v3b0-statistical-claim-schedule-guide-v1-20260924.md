# RDINP V3-B0 D7 statistical claim schedule — v1

Status: owner-input template. It is not a qualification result, protocol freeze,
approval, or authorization for a host run.

## Why this companion exists

The owner-intake form records D7's family-wise claim count `M`, but it does not
identify the individual claims counted by `M`. The timing inventory currently
lists 12 logical operation families and gives arithmetic examples of `M=12`
for joint D/Rmax claims and `M=24` for separate D and Rmax claims. Those are
examples, not a selected route. Additional runtime/fault strata change the
claim universe, so a bare integer cannot establish what was tested.

This additive companion leaves the pinned owner-intake schema untouched. It
links the D7 selection to a line-by-line schedule, pins the two source records,
and requires every candidate operation-family × declared combined stratum ×
metric cell to be either claimed or explicitly excluded with rationale and
evidence. The combined stratum row avoids silently assuming that runtime and
fault strata form a Cartesian product.

## Owner selections still required

Do not fill these fields by inference. The owner must first select D1. If D1
selects a statistical route (B or C), D7 must supply applicability, target
success probability, family-wise confidence, `M`, independent-unit definition,
retry transitions per block, planned blocks per claim, rationale, recorder,
timestamp, and evidence. The owner must also choose:

1. `claimConstruction`: `JOINT_D_AND_RMAX` or `SEPARATE_D_AND_RMAX`;
2. `runtimeDomain` and each explicit combined runtime/fault stratum;
3. full coverage or explicit exclusions;
4. the exact claim rows and, when applicable, documented exclusions;
5. a sample-size planning method and its evidence reference.

For each stratum and operation family, the joint route has one candidate cell
(`JOINT_D_RMAX`); the separate route has two (`D`, `RMAX`). Here `D` follows
the retry-dispatch-lag definition and `RMAX` follows the successful-response
latency definition in the pinned V3-B0 preregistration draft; their endpoint
semantics remain subject to the unresolved D11 choice. `M` must equal the
number of claimed rows, not the number of candidate or excluded rows. In
`FULL_COVERAGE`, every candidate cell must be claimed. In
`EXPLICIT_EXCLUSIONS`, claim and exclusion rows must partition the complete
candidate cell universe without duplicates or omissions.

The inventory's 12/24 examples are reproduced by one explicitly defined
stratum with full coverage. The current math helper reproduces the inventory's
zero-violation, fixed-N, Bonferroni examples exactly:

| Target success probability | Family-wise confidence | M=12 | M=24 |
| --- | ---: | ---: | ---: |
| 0.99 | 0.95 | 546 blocks/claim | 615 blocks/claim |
| 0.999 | 0.95 | 5,478 blocks/claim | 6,171 blocks/claim |

These are planning arithmetic under the stated independent/representative
block assumptions, not chosen targets or qualification evidence. If the owner
selects `ZERO_VIOLATION_BONFERRONI_FIXED_N`, the checker verifies that
`plannedBlocksPerClaim` is at least the exact minimum and records the selected
rule's zero-observed-violation acceptance assumption. If the owner selects
`OTHER_PREREGISTERED_METHOD`, the tool only checks that a method reference is
present; it explicitly reports that its arithmetic was not machine checked and
still requires independent statistical review. The checker does not choose a
route, infer strata, establish independence or representativeness, or claim
host timing qualification.

## Read-only audit

From the workspace root, run:

```powershell
python .\outputs\audit_rdinp_v3b0_statistical_claim_schedule_v1.py
python .\outputs\test_rdinp_v3b0_statistical_claim_schedule_v1.py
```

The schedule auditor and its regression tests use only the Python standard
library; they do not require `jsonschema` or SciPy.

The default blank form is expected to report not-ready until owner input is
complete. Even a complete schedule only becomes ready for independent review;
the tool always reports `approved=false`,
`protocolDecisionFrozen=false`, and `formalHostRunAllowed=false`.

If the intake or timing inventory changes, update the corresponding source
SHA-256 in the companion only after reviewing that change. A hash mismatch is
an intentional stop condition, not something the checker repairs.
