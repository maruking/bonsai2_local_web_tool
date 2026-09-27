"""Phase C-1 definition import, runtime protection, isolation and migration safety."""
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'webui'))
from backend.services.database import DatabaseFactory
from backend.services.migrations import MigrationRunner, discover
from features.step_tracker.service import Service


def project(ident='alpha', name='Alpha'):
    return f'''project:\n  id: {ident}\n  name: {name}\n  status: ACTIVE\nroot:\n  path: C:\\Projects\\{ident}\nrepository:\n  type: git\n  branch: main\nactors:\n  owner: [MARU]\n  planners: [CHAPPY_LOCAL]\n  implementers: [CODEX]\nstatus_policy:\n  implementation_complete: VERIFY\n  accepted_complete: DONE\n'''


def step(project_id='alpha', title='First', status='TODO'):
    return f'''step:\n  id: C-1\n  project_id: {project_id}\n  title: {title}\n  status: {status}\nobjective: Test objective\nactors:\n  implementer: [CODEX]\ninputs: [source]\noutputs: [result]\ngit:\n  branch: main\n  start_commit: {'a'*40}\n  result_commit: null\nnext_step: C-2\n'''


class StepTrackerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.db = DatabaseFactory(root / 'test.db')
        with closing(sqlite3.connect(self.db.path)) as con:
            with con:
                con.execute('CREATE TABLE existing_feature(id TEXT PRIMARY KEY, value TEXT)')
                con.execute('INSERT INTO existing_feature VALUES(?,?)', ('keep', 'original'))
        runner = MigrationRunner(self.db, discover(ROOT, owners={'step_tracker'}))
        self.assertEqual(len(runner.plan()), 2)
        runner.apply(root / 'migration.json', root / 'backup.db')
        self.root = root
        self.service = Service(self.db, root)

    def import_yaml(self, kind, source):
        preview = self.service.import_preview(kind, source, kind + '.yaml')
        self.assertEqual(preview['action'], 'ADD')
        self.service.import_apply(kind, source, kind + '.yaml', preview['fingerprint'])
        return preview

    def test_valid_invalid_yaml_and_duplicate_keys(self):
        self.import_yaml('project', project())
        self.assertEqual(self.service.repository.project('alpha')['name'], 'Alpha')
        for source in ['project:\n  id: missing\n', 'project:\n  id: one\n  id: two\n']:
            with self.assertRaises(ValueError): self.service.import_preview('project', source, 'project.yaml')
        self.import_yaml('step', step())
        self.assertEqual(self.service.repository.step('alpha', 'C-1')['status'], 'TODO')
        with self.assertRaises(ValueError): self.service.import_preview('step', 'step:\n  id: bad\n', 'step.yaml')
        self.assertEqual(len(self.service.repository.steps('alpha')), 1)

    def test_add_update_no_change_status_protection_and_preview(self):
        self.import_yaml('project', project())
        source = step()
        self.import_yaml('step', source)
        unchanged = self.service.import_preview('step', source, 'step.yaml')
        self.assertEqual(unchanged['action'], 'NO_CHANGE')
        self.service.repository.status('alpha', 'C-1', 'DOING')
        result = {'step': {'id': 'C-1', 'title': 'First', 'status': 'VERIFY'}, 'execution_summary': 'ok'}
        self.service.repository.status('alpha', 'C-1', 'VERIFY', result=result, result_commit='b'*40)
        changed = step(title='Revised')
        preview = self.service.import_preview('step', changed, 'step.yaml')
        self.assertEqual(preview['action'], 'UPDATE')
        self.assertTrue(preview['status_conflict'])
        self.assertTrue(any(d['field'] == 'step' for d in preview['changes']))
        self.service.import_apply('step', changed, 'step.yaml', preview['fingerprint'])
        row = self.service.repository.step('alpha', 'C-1')
        self.assertEqual(row['title'], 'Revised')
        self.assertEqual(row['status'], 'VERIFY')
        self.assertEqual(row['result_commit'], 'b'*40)
        self.assertEqual(row['result'], result)
        self.assertEqual(row['start_commit'], 'a'*40)
        self.assertEqual(row['definition_version'], 2)

    def test_conflict_and_stale_preview(self):
        self.import_yaml('project', project())
        source = step()
        self.import_yaml('step', source)
        preview = self.service.preview('step', source, 'project_control/steps/other.yaml')
        self.assertEqual(preview['action'], 'CONFLICT')
        changed = step(title='New')
        one = self.service.import_preview('step', changed, 'step.yaml')
        two = self.service.import_preview('step', step(title='Second'), 'step.yaml')
        self.service.import_apply('step', step(title='Second'), 'step.yaml', two['fingerprint'])
        with self.assertRaises(ValueError): self.service.import_apply('step', changed, 'step.yaml', one['fingerprint'])

    def test_two_projects_same_step_id_and_next_transition(self):
        for ident in ('alpha', 'beta'):
            self.import_yaml('project', project(ident))
            self.import_yaml('step', step(ident))
        self.assertEqual(len(self.service.repository.steps('alpha')), 1)
        self.assertEqual(len(self.service.repository.steps('beta')), 1)
        self.service.repository.status('alpha', 'C-1', 'DOING')
        self.assertEqual(self.service.repository.step('beta', 'C-1')['status'], 'TODO')
        with self.assertRaises(ValueError): self.service.repository.status('alpha', 'C-1', 'DONE')
        self.service.repository.status('alpha', 'C-1', 'VERIFY', result={'result': 'ok'}, result_commit='c'*40)
        other = step('alpha').replace('id: C-1', 'id: C-2').replace('title: First', 'title: Second')
        self.import_yaml('step', other)
        outcome = self.service.repository.accept_and_start('alpha', 'C-1', 'C-2')
        self.assertEqual(outcome['previous']['status'], 'DONE')
        self.assertEqual(outcome['current']['status'], 'DOING')
        self.assertEqual(self.service.repository.step('beta', 'C-1')['status'], 'TODO')

    def test_manual_sync_snapshot_and_existing_data(self):
        control = self.root / 'project_control'
        (control / 'steps').mkdir(parents=True)
        (control / 'project.yaml').write_text(project(), encoding='utf-8')
        (control / 'steps' / 'C-1.yaml').write_text(step(), encoding='utf-8')
        preview = self.service.sync_preview()
        self.assertEqual([e['action'] for e in preview], ['ADD', 'ADD'])
        self.service.sync_apply([{'path': e['path'], 'fingerprint': e['fingerprint']} for e in preview])
        self.assertTrue(all(e['action'] == 'NO_CHANGE' for e in self.service.sync_preview()))
        self.service.repository.status('alpha', 'C-1', 'DOING')
        self.service.repository.status('alpha', 'C-1', 'VERIFY', result={'execution_summary': 'complete'}, result_commit='d'*40)
        snap = self.service.snapshot('alpha', 'C-1')
        self.assertTrue((self.root / snap['path']).is_file())
        self.assertEqual(snap['snapshot']['runtime']['status'], 'VERIFY')
        self.assertIn('status: TODO', (control / 'steps' / 'C-1.yaml').read_text(encoding='utf-8'))
        with self.db.connect() as con:
            self.assertEqual(con.execute('SELECT value FROM existing_feature WHERE id="keep"').fetchone()[0], 'original')
            self.assertEqual(con.execute('PRAGMA integrity_check').fetchone()[0], 'ok')

    def test_sync_conflict_for_duplicate_identity_and_missing_project(self):
        control = self.root / 'project_control'
        (control / 'steps').mkdir(parents=True)
        (control / 'project.yaml').write_text(project(), encoding='utf-8')
        (control / 'steps' / 'C-1.yaml').write_text(step(), encoding='utf-8')
        (control / 'steps' / 'duplicate.yaml').write_text(step(title='Duplicate'), encoding='utf-8')
        entries = self.service.sync_preview()
        self.assertEqual([x['action'] for x in entries], ['ADD', 'CONFLICT', 'CONFLICT'])
        with self.assertRaises(ValueError):
            self.service.sync_apply([{'path': e['path'], 'fingerprint': e['fingerprint']} for e in entries])
        self.assertIsNone(self.service.repository.project('alpha'))
        (control / 'steps' / 'duplicate.yaml').unlink()
        entries = self.service.sync_preview()
        with self.assertRaises(ValueError):
            self.service.sync_apply([{'path': entries[1]['path'], 'fingerprint': entries[1]['fingerprint']}])
        self.assertIsNone(self.service.repository.step('alpha', 'C-1'))


if __name__ == '__main__':
    unittest.main()
