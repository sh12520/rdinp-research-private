"""Read-only handoff checks plus an explicitly generated *new* handoff manifest.
No project imports, test execution, network, SQLite writes or archive modification.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]
HANDOFF = ROOT / 'docs/handoff'
C2 = ROOT / 'outputs/rdinp-a1-candidate-2-20261008'
RUN = C2 / 'runs/20261008T122605Z-5d47e005'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(creating_manifest=False):
    identity = json.loads((RUN / 'identity.json').read_text(encoding='utf-8'))
    mismatches = []
    for item in identity['source']:
        path = RUN / 'source' / item['path']
        if not path.is_file() or path.stat().st_size != item['bytes'] or digest(path) != item['sha256']:
            mismatches.append(item['path'])
    execution = json.loads((RUN / 'execution.json').read_text(encoding='utf-8'))
    decoded = {}
    for label in ('stdout', 'stderr'):
        raw = base64.b64decode(execution[label + 'Base64'], validate=True)
        if hashlib.sha256(raw).hexdigest() != execution[label + 'Sha256']:
            mismatches.append('execution/' + label)
        decoded[label] = raw.decode('utf-8')
    methods = re.findall(r'^(test_\w+) \((test_(?:candidate|minimal_fixes))\.', decoded['stderr'], re.M)
    counts = {module: sum(1 for _, found in methods if found == module)
              for module in ('test_candidate', 'test_minimal_fixes')}
    if counts != {'test_candidate': 39, 'test_minimal_fixes': 13} or execution['exitCode'] != 0:
        mismatches.append('saved test identity/count/exit')
    links, broken = [], []
    for doc in sorted(HANDOFF.glob('*.md')):
        for target in re.findall(r'\]\(([^)]+)\)', doc.read_text(encoding='utf-8')):
            if re.match(r'https?://|[A-Za-z]:/', target):
                continue
            target = target.split('#', 1)[0].strip('<>')
            if not target:
                continue
            links.append((doc.name, target))
            resolved = (doc.parent / target).resolve()
            expected_new_manifest = creating_manifest and resolved == HANDOFF / 'SNAPSHOT_MANIFEST.json'
            if not resolved.exists() and not expected_new_manifest:
                broken.append({'document': doc.name, 'target': target})
    receipt = json.loads((RUN / 'run-receipt.json').read_text(encoding='utf-8'))
    leaf = json.loads((C2 / 'candidate-archive-v1/RECEIPT.json').read_text(encoding='utf-8'))
    delivery = json.loads((C2 / 'delivery-v1/RECEIPT.json').read_text(encoding='utf-8'))
    for field, expected in [('sourceSnapshotId', identity['sourceSnapshotId']),
                            ('runArtifactId', receipt['runArtifactId']),
                            ('archiveId', leaf['archiveId'])]:
        if delivery.get(field) != expected or (field in leaf and leaf[field] != expected):
            mismatches.append('receipt identity/' + field)
    head = subprocess.run(['git', 'rev-parse', '--verify', 'HEAD'], cwd=ROOT,
                          capture_output=True, text=True).stdout.strip() or None
    return {'snapshotDate': '2026-10-12', 'historicalRunGitHead': None,
            'backupGitHeadAtCheck': head,
            'sourceFilesVerified': len(identity['source']), 'sourceMismatches': mismatches,
            'savedOriginalTests': counts['test_candidate'], 'savedNewTests': counts['test_minimal_fixes'],
            'savedExitCode': execution['exitCode'], 'linksChecked': len(links), 'brokenLinks': broken,
            'sourceSnapshotId': identity['sourceSnapshotId'], 'runArtifactId': receipt['runArtifactId'],
            'archiveId': leaf['archiveId'], 'deliveryId': delivery['deliveryId'],
            'scope': 'FILE_IDENTITY_AND_SAVED_RECORDS_ONLY_NOT_PROTOCOL_TEST_OR_FULL_ARCHIVE_RECHECK'}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--record', action='store_true', help='Write only new handoff snapshot manifest')
    args = ap.parse_args()
    result = verify(creating_manifest=args.record)
    if result['sourceMismatches'] or result['brokenLinks']:
        print(json.dumps(result, ensure_ascii=False))
        raise SystemExit(1)
    if args.record:
        paths = [p for p in HANDOFF.glob('*') if p.is_file() and p.name not in
                 ('SNAPSHOT_MANIFEST.json', 'BACKUP_SCOPE_MANIFEST.json')]
        paths += [ROOT / x for x in ('AGENTS.md', '.gitignore', '.gitattributes') if (ROOT / x).is_file()]
        paths += [ROOT / 'outputs/rdinp-final-goal-v1-20260924.md',
                  ROOT / 'outputs/rdinp-a-local-acceptance-and-paper-review-20261009/A-OWNER-ACCEPTANCE.md']
        paths += sorted((ROOT / 'outputs/rdinp-paper-final-audit-20261009').glob('*.md'))
        pins = [{'path': p.relative_to(ROOT).as_posix(), 'bytes': p.stat().st_size, 'sha256': digest(p)}
                for p in sorted(set(paths))]
        (HANDOFF / 'SNAPSHOT_MANIFEST.json').write_text(json.dumps({'checks': result, 'pins': pins,
            'selfExcluded': True, 'ownerApproval': 'NOT_NEW_APPROVAL', 'backupPushed': False},
            ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        result = verify()
        if result['sourceMismatches'] or result['brokenLinks']:
            print(json.dumps(result, ensure_ascii=False))
            raise SystemExit(1)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
