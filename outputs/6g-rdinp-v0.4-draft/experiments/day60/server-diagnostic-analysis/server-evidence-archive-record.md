# Day60 B2 server evidence archive record

Status: `DOWNLOADED_AND_INDEPENDENTLY_VERIFIED`

The following values were reported by the server Codex CLI on 2026-09-20 and independently reproduced after local download.

| Field | Reported value |
|---|---|
| source directory | `/home/apple/rdinp-day60-b2-diagnostic/server-udp-run1` |
| original evidence files | 362 |
| evidence-tree SHA-256 | `272ef14451fc99b8007cdd01415935fad3faebc1eda83049536f20c365df368e` |
| archive | `/home/apple/rdinp-day60-b2-server-udp-run1-20260920.tar.gz` |
| archive bytes | 144,300 |
| archive SHA-256 | `b5b229d68d23f24475e21a1c846300933b0051e066cd5b365b50816b744baed3` |
| archive entries | 440 |

The server operation reported that it used no `sudo`, did not rerun either the diagnostic or a formal matrix, and did not modify the original evidence.

Local acceptance gates after download:

1. filename is exactly `rdinp-day60-b2-server-udp-run1-20260920.tar.gz`;
2. size is exactly 144,300 bytes;
3. archive SHA-256 matches the reported value;
4. archive lists exactly 440 entries;
5. safe extraction contains the 362 original evidence files plus the frozen plan and package metadata;
6. recomputed relative-path evidence-tree digest matches the reported value;
7. extracted `summary.json` matches the previously reported 72/72 valid summary.

All seven gates passed. Local archive path: `outputs/rdinp-day60-b2-server-udp-run1-20260920.tar.gz`. Safe extraction path: `outputs/day60-b2-server-udp-run1-extracted`. Full independent analysis is in `full-evidence-analysis-v1/`.
