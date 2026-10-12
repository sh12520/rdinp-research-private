# Preserved static-review failure (terminal transcription)

Command: D:/Anaconda3/python.exe audit_minimal_static.py static-review-v2
Exit code: 1, AssertionError: immutable start sampled once (line 36); output directory not created.
Exact invoked auditor is saved adjacent before repair. The text count included phase_start=self.clock.now() as a substring of start=self.clock.now(), hence a false positive. Repair uses AST target Name(id='start') rather than substring. It still requires exactly one immutable start assignment and its clock.now() value.

Procedure deviation: the orchestration batch did not gate the next command on this exit code. Targeted run 20261008T122520Z-39293005 therefore executed (13/13, exit 0) before the corrected scope audit passed. It is retained but will not substitute for the ordered post-audit directed and full final validation. No condition was weakened, no historical evidence was modified.
