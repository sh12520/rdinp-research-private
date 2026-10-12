# Calibration V2 preregistration

## Fixed question

Can a cross-host UDP clock-calibration exchange collect all 25 timestamp
samples and close consistently despite up to two consecutive losses in either
direction, while terminating within fixed local deadlines?

## Fixed parameters

| Parameter | Value |
|---|---:|
| UDP port | 46061 |
| logical samples | 25 |
| consecutive loss bound `B` | 2 |
| attempts per round trip | 9 |
| per-attempt timeout | 250 ms |
| inter-sample spacing | 100 ms |
| client absolute deadline | 70 s |
| server ready timeout | 600 s |
| server session timeout | 75 s |
| finish linger | 3 s |
| assumed maximum one-way delay | 100 ms |
| timestamp error | 2 ms |
| certificate validity | 1 s |
| assumed relative drift | 100 ppm |
| profile clock-offset ceiling | 100 ms |

## Success gates

- both endpoint processes exit with code zero;
- exactly 25 unique logical sequences appear at both layers;
- every accepted client sample maps to a server `(sequence, attempt)` record;
- no attempt exceeds 9 transmissions;
- the server accepts the bounded finish handshake;
- both sides complete before their fixed deadlines;
- the clock-interval intersection is non-empty and its expiry bound is no
  greater than 100 ms;
- analyzer returns `analysisValid=true`, `errors=[]`;
- the output remains labelled `formalQualification=false`.

Any failed gate invalidates the run.  A failed directory must be preserved and
must not be rerun or overwritten.
