# Minimal local use / evidence recovery

Revision RDINP-A1-CANDIDATE-2. Python 3.13.9 + pinned requirements.txt were used; the default local Python lacked cryptography, so use D:/Anaconda3/python.exe here. No installation/remote access is required or performed. Dependencies/interpreter/SQLite/OpenSSL versions and executable SHA are in each run identity; this is not a hermetic or qualified host image.

Standalone actual bilateral HTTP demo (only 127.0.0.1 ephemeral port, new directory, nonproduction generated keys):

```powershell
D:/Anaconda3/python.exe local_demo.py demos/owner-local-01
```

The directory must be a new descendant of this candidate. It contains identity, public trust/plan/policy/timing inputs, both event logs, authority/client SQLite and result; existing directory is never overwritten. Private fixture keys stay in memory, not production credentials. Authority/Responder/Initiator are importable local APIs; no public network deployment CLI is offered or authorized. STOP: do not adapt bind/destination to remote hosts under this authorization.

Bounded same-version regression (new run with immutable source before execution):

```powershell
D:/Anaconda3/python.exe run_validation.py
```

Candidate-2 first runs `run_validation.py --targeted` (13 repair methods), then the command above (39 original + 13 repair methods). Static source review uses `audit_contract.py <new-json>` and `audit_minimal_static.py <new-directory>`; both must save evidence before test execution. Existing directories and reports must not be overwritten. No changed source may reuse a previous run identity.

This is an explicit command for the Owner-authorized minimal-repair local check, not an instruction for automation to keep rerunning a completed candidate. All runs/negative witnesses are preserved. Identity and run receipt provide distinct sourceSnapshotId/runArtifactId. Reports must not add their test counts into a single run. The final Candidate-2 conformance index will name the exact acceptance run. Candidate-1 is never modified or repackaged as Candidate-2.

Offline review of a saved run, without starting protocol/tests:

```powershell
D:/Anaconda3/python.exe review_saved_run.py runs/<run> reviews/<new-report>.json
```

This reviewer uses its own integer JCS/digests and public ES256 checks; SQLite bytes are deserialized into private query-only memory. It checks signed request/reply→arrival→same SQL body/effect transaction→client verify/latch/persist/publication identity. Hash-consistent private-view negative control at latch equality must be rejected. A review is saved even on failure; do not overwrite/relabel an earlier failure. It is coherence evidence, not execution attestation, protocol proof or B qualification.

Clock IDs/boot labels are explicit unqualified fixtures. The default raw monotonic ns safe-integer profile admits only timestamps <=2^53−1 (about 104 days at ns units). Out-of-range/regression admission fails; never silently subtract a new origin or refresh a negotiation deadline. A trusted boot/origin/rate and all hard timing/storage/loss bounds require B authorization and evidence. Ordinary SQLite/OS does not guarantee worst-case commit tail; the intentional overrun test preserves the actual committed effect and violation.

Recovery is offline only: open the existing client with the same contract/trust and call recover_offline(), or inspect retained authority receipts/database. Never call run() with a new key to resolve unknown effects; existing state rejects restarting normal negotiation. Known receipt evidence survives confirmation loss/process restart. Power-loss/media-corruption/production trust/real physical allocation are not qualified by these local operations.

Archive uses content objects + external manifest receipt (no self-hash cycle), HEAD=null. A1–A7 candidate acceptance and any final release remain Owner review. B and broader final research goal are not complete.
