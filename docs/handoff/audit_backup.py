"""Offline backup inventory only; never imports/executes project code or contacts hosts.

Reports contain paths/kinds/line numbers, never matched credential values.
No existing research files are edited. Generated reports stay in private-audit/.
Heuristics are not a guarantee that no secrets or third-party rights issues exist.
"""
import argparse
import bisect
import base64
import collections
import hashlib
import json
import os
from pathlib import Path
import re

TEXT = {'.md', '.py', '.js', '.mjs', '.cjs', '.ts', '.json', '.yaml', '.yml',
        '.toml', '.txt', '.ps1', '.sh', '.tla', '.cfg', '.ini', '.patch', '.diff',
        '.csv', '.jsonl', '.xml', '.html', '.css'}
CACHE = {'.git', 'node_modules', '.venv', 'venv', '__pycache__', '.pytest_cache',
         '.mypy_cache', '.next', '.cache', 'dist', 'build'}
RAW = {'runs', 'cases', 'data', 'objects', 'raw', 'raw-data', 'captured',
       'captures', 'pcap', 'local-evidence', 'demo-output'}
PATTERNS = {
    'PRIVATE_KEY_MARKER': re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----'),
    'PROVIDER_TOKEN': re.compile(r'\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|sk-(?:proj-)?[A-Za-z0-9_-]{24,}|xox[baprs]-[A-Za-z0-9-]{20,})\b'),
    'LITERAL_CREDENTIAL': re.compile(r'''(?i)(?:["']?(?:api[_-]?key|access[_-]?token|auth[_-]?token|password|passwd|client[_-]?secret|ssh[_-]?password|private[_-]?key)["']?)\s*[:=]\s*["']([^"'\r\n]{4,})["']'''),
    'URL_USERINFO': re.compile(r'(?i)https?://[^/\s:@]+:[^/\s@]+@'),
    'LITERAL_BEARER': re.compile(r'''(?i)["'](?:authorization)["']\s*[:=]\s*["']Bearer\s+[A-Za-z0-9._~-]{16,}["']'''),
    'REMOTE_SSH_TARGET': re.compile(r'(?i)\b(?:ssh|scp|sftp)\b[^\r\n]{0,100}\b[A-Za-z_][\w.-]*@(?:[\w.-]+)'),
    'HOST_ADDRESS': re.compile(r'(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])'),
}
PLACEHOLDER = re.compile(r'(?i)^(?:none|null|true|false|test|dummy|example|placeholder|changeme|your[_-].*|<.*>|\$.*|\{.*|[a-f0-9]{64})$')


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def classify(rel, size, findings, scan):
    parts = rel.split('/')
    lower = rel.lower()
    name = parts[-1].lower()
    if any(x in CACHE or x in ('staging', 'stage') or x.startswith('.rdinp') for x in parts) or parts[0] in ('work', 'tmp'):
        return 'EXCLUDE_WORK_CACHE_OR_THIRD_PARTY'
    if lower.startswith('docs/handoff/private-audit/'):
        return 'LOCAL_AUDIT_ONLY'
    if any(x['kind'] != 'HOST_ADDRESS' for x in findings):
        return 'HOLD_CREDENTIAL_OR_AUTH_REVIEW'
    if findings:
        return 'HOLD_HOST_METADATA_REVIEW'
    if name.startswith('.env') or re.search(r'(?i)(?:^|[._-])(?:credentials?|secrets?)(?:[._-]|$)', name) or name in ('id_rsa', 'id_ed25519', 'trust.json', 'auth.json'):
        return 'HOLD_AUTH_FILENAME'
    c2 = 'outputs/rdinp-a1-candidate-2-20261008/'
    frozen_run = c2 + 'runs/20261008T122605Z-5d47e005/'
    source_or_metadata = rel.startswith(frozen_run + 'source/') or (
        rel.startswith(frozen_run) and rel[len(frozen_run):] in
        ('identity.json', 'execution.json', 'run-manifest.json', 'run-receipt.json')) or (
        rel in {c2 + folder + '/' + entry for folder in ('candidate-archive-v1', 'delivery-v1')
                for entry in ('MANIFEST.json', 'RECEIPT.json', 'VERIFICATION.json')})
    if not source_or_metadata and (any(x in RAW or x.startswith('candidate-archive') or x.startswith('local-evidence') for x in parts) or 'extracted' in lower or name.endswith(('.sqlite', '.sqlite3', '.db', '.db-wal', '.db-shm', '.pcap', '.pcapng', '.jsonl', '.csv'))):
        return 'HOLD_RAW_EVIDENCE_OR_DATA'
    if size > 5 * 1024 * 1024:
        return 'HOLD_LARGE_FILE'
    if scan != 'TEXT_SCANNED':
        return 'HOLD_BINARY_OR_UNSCANNED'
    # Only first-party working candidates; scope approval is still required.
    if parts[0] in ('outputs', 'docs', 'tools') or rel in ('AGENTS.md', '.gitignore', '.gitattributes'):
        return 'PROPOSE_TEXT_REVIEWED_HEURISTIC'
    return 'HOLD_SCOPE_REVIEW'


def scan_text(text):
    found = []
    newlines = [match.start() for match in re.finditer('\n', text)]
    for kind, pattern in PATTERNS.items():
        for match in pattern.finditer(text):
            if kind == 'LITERAL_CREDENTIAL':
                value = match.group(1)
                if PLACEHOLDER.fullmatch(value) or len(set(value)) <= 1 or 'PRIVATE KEY' in value or '\\n' in value:
                    continue
            if kind == 'HOST_ADDRESS':
                numbers = [int(x) for x in match.group().split('.')]
                if max(numbers) > 255 or numbers[0] in (0, 127) or match.group() in ('255.255.255.255', '192.0.2.1', '198.51.100.1', '203.0.113.1'):
                    continue
                # Version strings can produce false positives. Preserve for review.
            found.append({'kind': kind, 'line': bisect.bisect_left(newlines, match.start()) + 1})
    return found


def scan_file(path):
    try:
        raw = path.read_bytes()
        if b'\0' in raw:
            return 'BINARY_NOT_SCANNED', []
        text = raw.decode('utf-8-sig')
    except (OSError, UnicodeError):
        return 'READ_OR_ENCODING_NOT_SCANNED', []
    found = scan_text(text)
    # Inspect captured execution stdout/stderr without running their producer.
    if path.name == 'execution.json':
        try:
            obj = json.loads(text)
            for key, value in obj.items():
                if key.endswith('Base64') and isinstance(value, str):
                    decoded = base64.b64decode(value, validate=True).decode('utf-8')
                    for item in scan_text(decoded):
                        item['encodedField'] = key
                        found.append(item)
        except (ValueError, UnicodeError, AttributeError):
            return 'ENCODED_EXECUTION_NOT_SCANNED', found
    return 'TEXT_SCANNED', found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2])
    args = ap.parse_args()
    root = args.root.resolve()
    out = root / 'docs/handoff/private-audit'
    out.mkdir(parents=True, exist_ok=True)
    rows, skipped = [], []
    for base, dirs, files in os.walk(root, followlinks=False):
        dirs.sort(); files.sort()
        for folder in list(dirs):
            path = Path(base) / folder
            if folder in CACHE or path.is_symlink() or path == out:
                skipped.append(path.relative_to(root).as_posix())
                dirs.remove(folder)
        for name in files:
            path = Path(base) / name
            rel = path.relative_to(root).as_posix()
            if path.is_symlink():
                skipped.append(rel)
                continue
            size = path.stat().st_size
            eligible = path.suffix.lower() in TEXT or name in ('.gitignore', '.gitattributes', '.env', 'id_rsa', 'id_ed25519') or path.suffix.lower() in ('.pem', '.key')
            if eligible and size <= 5 * 1024 * 1024:
                scan, findings = scan_file(path)
            else:
                scan, findings = 'BINARY_LARGE_OR_TYPE_NOT_SCANNED', []
            disposition = classify(rel, size, findings, scan)
            rows.append({'path': rel, 'bytes': size, 'scan': scan, 'findings': findings,
                         'disposition': disposition,
                         'sha256': sha(path) if disposition == 'PROPOSE_TEXT_REVIEWED_HEURISTIC' else None})
    summary = {'snapshotDate': '2026-10-12', 'rootGitHead': None, 'protocolTestsRun': False,
               'scope': 'OFFLINE_BACKUP_AUDIT_NOT_SECRET_FREE_CERTIFICATION',
               'filesInventoried': len(rows), 'bytesInventoried': sum(x['bytes'] for x in rows),
               'dispositions': dict(sorted(collections.Counter(x['disposition'] for x in rows).items())),
               'findingsByKind': dict(sorted(collections.Counter(y['kind'] for x in rows for y in x['findings']).items())),
               'skippedDirectoriesOrLinks': skipped}
    (out / 'inventory.json').write_text(json.dumps({'summary': summary, 'files': rows}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (out / 'findings.json').write_text(json.dumps([x for x in rows if x['findings']], ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    proposal = [x for x in rows if x['disposition'] == 'PROPOSE_TEXT_REVIEWED_HEURISTIC']
    (out / 'proposed-files.json').write_text(json.dumps(proposal, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (out / 'proposed-paths.txt').write_text(''.join(x['path'] + '\n' for x in proposal), encoding='utf-8')
    print(json.dumps({k: v for k, v in summary.items() if k != 'skippedDirectoriesOrLinks'}, ensure_ascii=False))


if __name__ == '__main__':
    main()
