"""C-1-2 project-root agent files, template approval and local Git remote tests."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'webui'))
from backend.services.database import DatabaseFactory
from backend.services.migrations import MigrationRunner, discover
from features.step_tracker.bootstrap import ProjectBootstrap
from features.step_tracker.service import Service


def fields(root, ident='new-ai-project', remote=''):
    return dict(id=ident, name='New AI Project', description='A small test project', root_path=str(root),
                branch='main', owner='MARU', planner='CHAPPY_LOCAL', implementer='CODEX',
                architecture='Vanilla JS and Python.', runtime='Local CPU.', notes='Project-specific note.',
                remote_name='origin', remote_url=remote)


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db = DatabaseFactory(self.root / 'test.db')
        with closing(sqlite3.connect(self.db.path)) as con:
            with con:
                con.execute('CREATE TABLE old_data(id TEXT PRIMARY KEY)')
                con.execute('INSERT INTO old_data VALUES("keep")')
        MigrationRunner(self.db, discover(ROOT, owners={'step_tracker'})).apply(
            self.root / 'plan.json', self.root / 'before.db')
        self.service = Service(self.db, self.root)

    def test_new_project_creates_real_root_files_git_and_optional_remote(self):
        destination = self.root / 'external'
        values = fields(destination, remote='https://example.invalid/new-ai-project.git')
        preview = self.service.bootstrap.preview_new(values)
        self.assertEqual(preview['action'], 'ADD')
        self.assertEqual(preview['git_action'], 'INIT')
        self.assertFalse(destination.exists())
        row = self.service.bootstrap.apply_new(values, preview['fingerprint'])
        self.assertEqual(row['installed_version'], 1)
        self.assertEqual(row['agents_template'], 'common-ai-development')
        self.assertEqual(row['agents_output_path'], 'AGENTS.md')
        self.assertTrue((destination / 'AGENTS.md').is_file())
        self.assertFalse((destination / 'AGENTS.md').is_symlink())
        self.assertEqual((destination / 'AGENTS.md').read_bytes(), self.service.bootstrap.content)
        self.assertIn('Vanilla JS and Python.', (destination / 'PROJECT_CONTEXT.md').read_text(encoding='utf-8'))
        self.assertTrue((destination / 'project_control/project.yaml').is_file())
        self.assertEqual(subprocess.check_output(['git', 'remote', 'get-url', 'origin'], cwd=destination, text=True).strip(),
                         values['remote_url'])
        self.assertEqual(subprocess.check_output(['git', 'branch', '--show-current'], cwd=destination, text=True).strip(), 'main')
        self.assertEqual(self.service.bootstrap.preview_new(values)['action'], 'CONFLICT')
        with self.db.connect() as con:
            self.assertEqual(con.execute('SELECT id FROM old_data').fetchone()[0], 'keep')
            self.assertEqual(con.execute('PRAGMA integrity_check').fetchone()[0], 'ok')

    def test_existing_agents_conflict_and_stale_preview(self):
        destination = self.root / 'occupied'; destination.mkdir()
        (destination / 'AGENTS.md').write_text('custom rules', encoding='utf-8')
        preview = self.service.bootstrap.preview_new(fields(destination))
        self.assertEqual(preview['action'], 'CONFLICT')
        self.assertIn('custom rules', (destination / 'AGENTS.md').read_text(encoding='utf-8'))
        fresh = self.root / 'fresh'
        values = fields(fresh)
        old = self.service.bootstrap.preview_new(values)
        fresh.mkdir(); (fresh / 'PROJECT_CONTEXT.md').write_text('someone else', encoding='utf-8')
        with self.assertRaises(ValueError):
            self.service.bootstrap.apply_new(values, old['fingerprint'])
        self.assertEqual((fresh / 'PROJECT_CONTEXT.md').read_text(encoding='utf-8'), 'someone else')

    def test_template_version_requires_preview_and_preserves_context(self):
        destination = self.root / 'external'
        values = fields(destination)
        preview = self.service.bootstrap.preview_new(values)
        self.service.bootstrap.apply_new(values, preview['fingerprint'])
        context = destination / 'PROJECT_CONTEXT.md'
        context.write_text(context.read_text(encoding='utf-8') + '\nOwner note.\n', encoding='utf-8')
        custom = self.root / 'template-v2' / 'config' / 'project_templates'
        custom.mkdir(parents=True)
        (custom / 'template.json').write_text(json.dumps(dict(id='common-ai-development', version=2,
            source='AGENTS_COMMON.md', output_path='AGENTS.md', context_path='PROJECT_CONTEXT.md')), encoding='utf-8')
        (custom / 'AGENTS_COMMON.md').write_text('<!-- template v2 -->\n# Updated rules\n', encoding='utf-8')
        manager = ProjectBootstrap(self.service.repository, self.root, custom.parents[1])
        self.assertTrue(manager.agents_status(values['id'])['update_available'])
        plan = manager.preview_agents(values['id'])
        self.assertEqual(plan['action'], 'UPDATE')
        with self.assertRaises(ValueError):
            manager.apply_agents(values['id'], plan['fingerprint'], False)
        self.assertEqual((destination / 'AGENTS.md').read_bytes(), self.service.bootstrap.content)
        result = manager.apply_agents(values['id'], plan['fingerprint'], True)
        self.assertEqual(result['installed_version'], 2)
        self.assertTrue(Path(result['backup_path']).is_file())
        self.assertEqual((destination / 'AGENTS.md').read_text(encoding='utf-8'), '<!-- template v2 -->\n# Updated rules\n')
        self.assertIn('Owner note.', context.read_text(encoding='utf-8'))
        project_yaml = (destination / 'project_control/project.yaml').read_text(encoding='utf-8')
        self.assertIn('installed_version: 2', project_yaml)
        self.assertEqual(self.service.repository.project(values['id'])['installed_version'], 2)
        # An old YAML value cannot roll back the actual installed version.
        (destination / 'project_control/project.yaml').write_text(project_yaml.replace('installed_version: 2', 'installed_version: 0'), encoding='utf-8')
        sync = next(x for x in self.service.sync_preview() if x.get('id') == values['id'])
        self.assertEqual(sync['action'], 'NO_CHANGE')
        self.assertEqual(self.service.repository.project(values['id'])['installed_version'], 2)

    def test_remote_preview_apply_and_external_step_sync(self):
        destination = self.root / 'external'
        values = fields(destination)
        plan = self.service.bootstrap.preview_new(values)
        self.service.bootstrap.apply_new(values, plan['fingerprint'])
        remote = self.service.bootstrap.preview_remote(values['id'], 'origin', 'https://example.invalid/one.git')
        self.assertEqual(remote['action'], 'ADD')
        with self.assertRaises(ValueError):
            self.service.bootstrap.apply_remote(values['id'], 'origin', remote['proposed_url'], remote['fingerprint'], False)
        self.service.bootstrap.apply_remote(values['id'], 'origin', remote['proposed_url'], remote['fingerprint'], True)
        changed = self.service.bootstrap.preview_remote(values['id'], 'origin', 'https://example.invalid/two.git')
        self.assertEqual(changed['action'], 'UPDATE')
        self.service.bootstrap.apply_remote(values['id'], 'origin', changed['proposed_url'], changed['fingerprint'], True)
        self.assertEqual(subprocess.check_output(['git', 'remote', 'get-url', 'origin'], cwd=destination, text=True).strip(),
                         changed['proposed_url'])
        steps = destination / 'project_control' / 'steps'; steps.mkdir()
        (steps / 'C-1.yaml').write_text('step:\n  id: C-1\n  project_id: new-ai-project\n  title: First\n  status: TODO\nobjective: Test external project sync.\n', encoding='utf-8')
        entry = next(x for x in self.service.sync_preview() if x.get('id') == 'C-1')
        self.assertEqual(entry['action'], 'ADD')
        self.service.sync_apply([{'path': entry['path'], 'fingerprint': entry['fingerprint']}])
        self.assertEqual(len(self.service.repository.steps(values['id'])), 1)


if __name__ == '__main__':
    unittest.main()
