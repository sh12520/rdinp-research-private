# Day26 strict analysis report

## Decision

Adopt `H_X_secure = S_X + B_X*R_X + D_X + P_X + 2*epsilon` for admission measured from signing start. Retain `H_X` only for the post-signature first-send timer origin. Enforce `M_X` before canonicalization/signing.

## Evidence

- Design: finite combinatorial boundary scan, not random sampling.
- Profiles: 2,916 across `B/R/D/P/epsilon/S/M`.
- Cases: 51,759, including 22,599 in-bound component cases and 29,160 boundary cases.
- Verification failures: 0.
- Deadline/guard violations: 0.
- False successes outside assumptions: 0.
- Secure-bound versus observed-maximum disagreements: 0.
- Legacy `H_X` false admissions when `S_X>0`: 1,944/1,944.

No confidence interval or p-value is reported because the target is the enumerated finite domain rather than a sampled population. Results do not establish hardware WCET or wireless lower-layer guarantees.

## Claim boundary

This study supports formula-to-executable-semantics consistency inside the declared finite domain. It does not justify treating Day25 P99 measurements as deterministic `S_X` or `P_X` values. Production canonical byte counts must come from an RFC 8785 implementation.
