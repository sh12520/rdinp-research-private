# Day40 — Feedback-aware reselection audit

Runs a paired legacy/corrected transport-selection audit across 7,776 contracts and 31,104 corrected candidates. It distinguishes safe unchanged selections, mode switches, hard misadmissions and prior rejections, then quantifies the nominal-wire cost of repair.

```powershell
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day40\Test-FeedbackAwareSelection.ps1'
```

All percentages are complete finite-grid proportions, not deployment probabilities.
