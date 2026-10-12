"""Offline Git backup review/inventory; never executes research code or tests.

Writes only local private-audit files. Matching text is never included in reports.
Bounded patterns avoid quadratic scans of long encoded evidence records.
"""
import base64
import collections
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'docs/handoff/private-audit'
spec = importlib.util.spec_from_file_location('backup_inventory_only', ROOT / 'docs/handoff/audit_backup.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)  # Only the standalone file scanner, not protocol modules.
PATTERNS = {
    'EMAIL': re.compile(r'(?<![\w.+-])[\w.+-]{1,64}@[\w.-]{1,190}\.[A-Za-z]{2,20}\b'),
    'ABSOLUTE_LOCAL': re.compile(r'(?:[A-Za-z]:[\\/]|/home/|/Users/|/root/|/mnt/|/tmp/)[^\s"\x27]{0,300}'),
    'RIGHTS_MARKER': re.compile(r'(?i)copyright|all rights reserved|creative commons|SPDX-License-Identifier'),
    'SENSITIVE_FILENAME': re.compile(r'(?i)(?:\.pem$|\.key$|\.p12$|\.pfx$|(?:^|/)(?:auth|trust|credentials|secrets)\.json$)'),
}


def write(name, obj):
    (OUT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def category(rel):
    lower = rel.lower()
    parts = lower.split('/')
    if parts[0] == 'work':
        return 'THIRD_PARTY_OR_WORKING_DOWNLOAD'
    if parts[0] == 'tmp':
        return 'TEMPORARY_WORKING_FILE'
    if lower.endswith(('.sqlite', '.sqlite3', '.db', '.db-wal', '.db-shm', '.pcap', '.pcapng')) or any(x in ('raw', 'raw-data', 'data', 'captures') for x in parts):
        return 'RAW_DATA_OR_DATABASE'
    if any(x in ('objects', 'delivery-v1') or x.startswith('candidate-archive') for x in parts):
        return 'IMMUTABLE_ARCHIVE_OR_ENVELOPE'
    if any(x in ('runs', 'cases', 'traces', 'logs') for x in parts) or lower.endswith(('.jsonl', '.log', '.out', '.err')):
        return 'RUN_TRACE_OR_LOG'
    if parts[0] == 'outputs':
        return 'RESEARCH_RESULT_SOURCE_OR_REPORT'
    return 'OTHER_PROJECT_FILE'


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    proposal = json.loads((OUT / 'proposed-files.json').read_text(encoding='utf-8'))
    accepted, held, informational, drift = [], [], [], []
    for item in proposal:
        path = ROOT / item['path']
        if audit.sha(path) != item['sha256']:
            drift.append(item['path'])
        state, hits = audit.scan_file(path)
        text = path.read_text(encoding='utf-8-sig')
        extra = {kind: sum(1 for _ in pat.finditer(text)) for kind, pat in PATTERNS.items() if pat.search(text)}
        if PATTERNS['SENSITIVE_FILENAME'].search(item['path']):
            extra['SENSITIVE_FILENAME'] = 1
        # Do not silently approve literal personal emails; Owner-supplied backup
        # email is used only for an explicitly labelled backup commit identity.
        reasons = [h['kind'] for h in hits]
        if 'EMAIL' in extra:
            reasons.append('EMAIL_MANUAL_REVIEW')
        if 'SENSITIVE_FILENAME' in extra:
            reasons.append('AUTH_FILENAME_DEFENSE')
        if 'RIGHTS_MARKER' in extra:
            reasons.append('RIGHTS_MANUAL_REVIEW')
        # Known workspace paths are internal historical references. Unknown host
        # addresses/SSH are already held above; exact paths still recorded locally.
        if extra:
            informational.append({'path': item['path'], 'kinds': extra})
        if state != 'TEXT_SCANNED':
            reasons.append(state)
        if reasons:
            held.append({'path': item['path'], 'reasons': sorted(set(reasons))})
        else:
            accepted.append({'path': item['path'], 'bytes': path.stat().st_size, 'sha256': audit.sha(path)})
    write('final-scope-provisional.json', accepted)
    write('scope-holds.json', held)
    write('additional-review.json', {'driftBeforeAuthorizedEdits': drift, 'informational': informational})
    allowed = {x['path'] for x in accepted}
    inventory, skipped = [], []
    for base, dirs, files in os.walk(ROOT, followlinks=False):
        dirs.sort()
        files.sort()
        for folder in list(dirs):
            p = Path(base) / folder
            if folder in audit.CACHE or p.is_symlink() or p == OUT:
                skipped.append({'path': p.relative_to(ROOT).as_posix(), 'reason': 'GIT_CACHE_DEPENDENCY_LINK_OR_LOCAL_AUDIT'})
                dirs.remove(folder)
        for name in files:
            p = Path(base) / name
            rel = p.relative_to(ROOT).as_posix()
            if rel in allowed:
                continue
            if p.is_symlink():
                skipped.append({'path': rel, 'reason': 'SYMLINK_NOT_FOLLOWED'})
                continue
            before = p.stat()
            digest = audit.sha(p)
            after = p.stat()
            inventory.append({'path': rel, 'bytes': after.st_size, 'sha256': digest,
                              'category': category(rel),
                              'stableDuringRead': before.st_size == after.st_size and before.st_mtime_ns == after.st_mtime_ns})
    summary = {'scope': 'LOCAL_OFFLINE_FILE_INVENTORY_NOT_DISASTER_BACKUP',
               'gitHeadAtInventory': subprocess.run(['git', 'rev-parse', '--verify', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip() or None,
               'provisionalFiles': len(accepted), 'provisionalBytes': sum(x['bytes'] for x in accepted),
               'heldFiles': len(held), 'remainingFiles': len(inventory),
               'remainingBytes': sum(x['bytes'] for x in inventory),
               'unstableFiles': [x['path'] for x in inventory if not x['stableDuringRead']],
               'categories': dict(collections.Counter(x['category'] for x in inventory)),
               'independentDestination': None, 'copied': False}
    write('raw-evidence-inventory-v1.json', {'summary': summary, 'files': inventory, 'skipped': skipped})
    print(json.dumps(summary, ensure_ascii=True))


if __name__ == '__main__':
    main()
