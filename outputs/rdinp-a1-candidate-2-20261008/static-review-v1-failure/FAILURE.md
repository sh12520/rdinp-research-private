# Preserved static-review failure (terminal transcription, not a protocol run)

Command: D:/Anaconda3/python.exe audit_minimal_static.py static-review-v1
Exit code: 1. No output directory was created (failure before mkdir).
Source at invocation: adjacent audit_minimal_static.py exact byte copy saved before repair.

Trace: audit(), line 28, before.read_text() in difflib.unified_diff; pathlib read_text used host default GBK.
UnicodeDecodeError: 'gbk' codec can't decode byte 0x94 in position 49: illegal multibyte sequence.

Cause: audit helper omitted explicit UTF-8 for UTF-8 baseline documentation. Repair: explicit UTF-8 only; checks/acceptance criteria unchanged. Protocol/tests were not started by this failed static audit. Exact original terminal output remains in this conversation; this file is a transcription, not fabricated captured stdout.
