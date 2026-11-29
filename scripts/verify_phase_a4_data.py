"""Read-only audit of the Phase A-4 baseline and live source metadata."""
import collections
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / 'webui'))
from backend.services.storage import storage
BACKUP = storage.root('backup') / 'phase-a-4-20260924-204348'
from backend.services.storage import storage


def main():
    old = sqlite3.connect((BACKUP / 'maru_workbench.db').as_uri() + '?mode=ro', uri=True)
    live = sqlite3.connect((storage.root('shared_data') / 'maru_workbench.db').as_uri() + '?mode=ro', uri=True)
    tables = [r[0] for r in old.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    result = {'tables': {}, 'model_sources': {}, 'workflow_sources': {}}
    for table in tables:
        # Opening Workflow Library performs its ordinary refresh of these timestamps.
        omit = {'last_seen'} if table == 'workflows' else set()
        columns = [r[1] for r in old.execute('PRAGMA table_info("' + table + '")') if r[1] not in omit]
        sql = 'SELECT ' + ','.join('"' + c + '"' for c in columns) + ' FROM "' + table + '"'
        before = collections.Counter(old.execute(sql).fetchall())
        after = collections.Counter(live.execute(sql).fetchall())
        result['tables'][table] = {'before': sum(before.values()), 'after': sum(after.values()),
                                   'missing_or_changed': sum((before - after).values())}
    workflow_failures = []
    for path, digest in old.execute('SELECT full_path,sha256 FROM workflows'):
        if not Path(path).is_file() or hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
            workflow_failures.append(path)
    result['workflow_sources'] = {'checked': old.execute('SELECT count(*) FROM workflows').fetchone()[0], 'failures': workflow_failures}
    asset_failures, asset_checked = [], 0
    for ident, root, relative, digest in old.execute("SELECT id,root_id,relative_path,sha256 FROM assets WHERE status='ready'"):
        path = storage.resolve(root, relative)
        asset_checked += 1
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            asset_failures.append(ident)
    result['existing_assets'] = {'checked': asset_checked, 'failures': asset_failures}
    cli_root = Path('C:/Users/maruk/Documents/ComfyUI/tools/model_management')
    cli_checked, cli_failures = 0, []
    for folder in ('data', 'reports', 'logs'):
        for source in (BACKUP / 'model_management' / folder).rglob('*'):
            if not source.is_file():
                continue
            relative = source.relative_to(BACKUP / 'model_management')
            target = cli_root / relative
            cli_checked += 1
            if not target.is_file() or hashlib.sha256(source.read_bytes()).digest() != hashlib.sha256(target.read_bytes()).digest():
                cli_failures.append(str(relative))
    result['original_cli_outputs'] = {'checked': cli_checked, 'failures': cli_failures}
    baseline = json.loads((BACKUP / 'model-source-metadata.json').read_text(encoding='utf-8'))
    config = json.loads((PROJECT / 'config/storage/model_registry.json').read_text(encoding='utf-8'))
    for item in config['storages']:
        root = Path(item['path'])
        current = sorted((p.relative_to(root).as_posix(), p.stat().st_size, p.stat().st_mtime_ns)
                         for p in root.rglob('*') if p.is_file())
        before = sorted(tuple(r) for r in baseline[item['code']])
        result['model_sources'][item['code']] = {'files': len(current), 'metadata_unchanged': before == current}
    result['integrity'] = live.execute('PRAGMA integrity_check').fetchone()[0]
    result['foreign_key_violations'] = len(live.execute('PRAGMA foreign_key_check').fetchall())
    print(json.dumps(result, ensure_ascii=False, indent=2))
    (PROJECT / 'results/phase-a4-data-verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    old.close()
    live.close()
    assert all(r['missing_or_changed'] == 0 for table, r in result['tables'].items() if table != 'workflow_scan_state')
    assert all(r['metadata_unchanged'] for r in result['model_sources'].values())
    assert not workflow_failures and not cli_failures and not asset_failures
    assert result['integrity'] == 'ok' and result['foreign_key_violations'] == 0


if __name__ == '__main__':
    main()
