# Day58 v2 offline analysis bundle

This directory contains a strict, evidence-first analysis of the frozen Day58 v2 execution.

- `analysis-report.md`: findings, evidence classification and next decision;
- `stats-appendix.md`: exact counts, descriptive timing statistics and inference limits;
- `figure-catalog.md`: purpose, caption requirements and interpretation for every figure;
- `figures/`: PDF and SVG scientific figures;
- `matrix-validation-corrected.json`: offline result after only the tcpdump singular/plural parser correction;
- `analysis-data.json`: machine-readable aggregate analysis;
- `trial-summary.csv`: one row per trial with final classification;
- `revalidate_v2.py`: imports the frozen validator and replaces only its tcpdump parser in memory;
- `analyze_v2.py`: reproducible aggregation and figure generator.

The raw evidence remains separately preserved under `outputs/day58-v2-invalid-evidence-extracted/rdinp-day58`. No file in that directory was edited.
