# Day26 figure catalog

## secure-bound-agreement.svg

- Claim: the maximum scanned in-bound completion time equals `H_X_secure` for every Profile.
- Data: `../profile-summary.csv`, 2,916 Profiles.
- Encoding: x is theoretical bound, y is scanned maximum, color is `S_X`; dashed line is equality.

## legacy-bound-false-admissions.svg

- Claim: using legacy `H_X` from signing start fails exactly when `S_X>0` in this domain.
- Data: `../profile-summary.csv`.
- Encoding: bar height is the number of falsely admitted Profiles at each `S_X` level.

## boundary-verdicts.svg

- Claim: all 10 boundary classes match their predeclared expected behavior.
- Data: `../class-summary.csv`, 2,916 cases per class.
- Encoding: green is expected behavior; orange would indicate a verification failure.
