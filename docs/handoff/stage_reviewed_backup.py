"""Explicit, audited first-snapshot staging only. No commit, push or research run.

Owner authorization required; reads prior offline approval set, rechecks all bytes,
and verifies staged Git blobs against the working-tree SHA-256 before returning.
Reports stay in ignored private-audit. No matched secret text is printed.
"""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'docs/handoff/private-audit'
spec = importlib.util.spec_from_file_location('backup_inventory_only', ROOT / 'docs/handoff/audit_backup.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def git(*args):
    return subprocess.run(['git', *args], cwd=ROOT, capture_output=True, check=True).stdout


def main():
    base = json.loads((OUT / 'final-scope-provisional.json').read_text(encoding='utf-8'))
    paths = {x['path'] for x in base}
    paths.update('docs/handoff/' + x for x in (
        'backup_scope_review.py', 'stage_reviewed_backup.py', 'BACKUP_EXECUTION.md',
        'RAW-EVIDENCE-BACKUP-PLAN.md'))
    rows, risks = [], []
    for rel in sorted(paths):
        path = ROOT / rel
        scan, findings = audit.scan_file(path)
        if scan != 'TEXT_SCANNED' or findings:
            risks.append({'path': rel, 'scan': scan, 'findings': findings})
        if path.is_symlink() or any(x in ('work', 'tmp', '.git', 'private-audit') for x in Path(rel).parts):
            risks.append({'path': rel, 'scan': 'FORBIDDEN_PATH'})
        rows.append({'path': rel, 'bytes': path.stat().st_size, 'sha256': audit.sha(path)})
    (OUT / 'final-scope-risk-check.json').write_text(json.dumps(risks, ensure_ascii=False, indent=2), encoding='utf-8')
    if risks:
        raise SystemExit('Scope has risks; see local private report. Not staged.')
    manifest_path = ROOT / 'docs/handoff/BACKUP_SCOPE_MANIFEST.json'
    manifest_path.write_text(json.dumps({
        'scope': 'REVIEWED_GIT_BACKUP_NOT_RAW_DISASTER_RECOVERY_OR_PROTOCOL_VALIDATION',
        'selfExcluded': True, 'files': rows,
        'countExcludingSelf': len(rows), 'bytesExcludingSelf': sum(x['bytes'] for x in rows),
        'remoteStatus': 'BLOCKED_AUTHENTICATION_AND_PERSONAL_ACCOUNT_CONFIRMATION',
        'rawBackupStatus': 'BLOCKED_DESTINATION_UNSPECIFIED',
        'D4': 'WAITING_OWNER_DECISION', 'D5': 'WAITING_OWNER_DECISION'},
        ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    rows.append({'path': manifest_path.relative_to(ROOT).as_posix(), 'bytes': manifest_path.stat().st_size,
                 'sha256': audit.sha(manifest_path)})
    scan, findings = audit.scan_file(manifest_path)
    if findings or scan != 'TEXT_SCANNED':
        raise SystemExit('Generated manifest requires review; not staged.')
    paths = {x['path'] for x in rows}
    pathspec = OUT / 'final-pathspec.nul'
    pathspec.write_bytes(b''.join(x.encode('utf-8') + b'\0' for x in sorted(paths)))
    # Explicit paths only; default-deny ignore rules remain enforced. No -A/-f.
    git('add', '--pathspec-from-file=' + str(pathspec), '--pathspec-file-nul')
    entries = git('ls-files', '--stage', '-z').split(b'\0')
    staged, modes = {}, {}
    for entry in entries:
        if not entry:
            continue
        meta, rel = entry.split(b'\t', 1)
        mode, oid, stage = meta.split(b' ')
        rel = rel.decode('utf-8')
        if stage != b'0' or mode not in (b'100644', b'100755'):
            raise SystemExit('Unexpected stage or gitlink/symlink; no commit.')
        staged[rel], modes[rel] = oid, mode.decode()
    if set(staged) != paths:
        raise SystemExit('Staged path set differs from approved explicit list; no commit.')
    # Batch read objects; do not normalize bytes or trust worktree-only hashes.
    payload = b''.join(staged[x] + b'\n' for x in sorted(staged))
    proc = subprocess.run(['git', 'cat-file', '--batch'], cwd=ROOT, input=payload,
                          capture_output=True, check=True)
    data, pos, failures = proc.stdout, 0, []
    expected = {x['path']: x for x in rows}
    for rel in sorted(staged):
        end = data.index(b'\n', pos)
        oid, kind, size = data[pos:end].split(b' ')
        size = int(size)
        pos = end + 1
        blob = data[pos:pos+size]
        pos += size + 1
        if kind != b'blob' or size != expected[rel]['bytes'] or hashlib.sha256(blob).hexdigest() != expected[rel]['sha256']:
            failures.append(rel)
    result = {'stagedFiles': len(staged), 'stagedBytes': sum(x['bytes'] for x in rows),
              'blobByteMismatches': failures, 'modes': sorted(set(modes.values())),
              'safeTextScanRisks': 0, 'remoteAttempted': False, 'protocolTestsRun': False}
    (OUT / 'staged-verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    (OUT / 'final-staged-files.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=True))
    if failures:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
