"""Model approvals and idle-only transitions without real GPU process changes."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch, Mock
from data_fixture import PROJECT
from backend.services import anima_models as models
from backend.services.runtime import Manager


class ModelTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        (self.root / 'config/storage').mkdir(parents=True)
        self.write('config/baseline.json', dict(model='official.gguf', runtime='server.exe', context=16384, spec_type='draft-mtp'))
        self.write('config/storage/locations.json', dict(model_runtime_root=str(self.root)))
        for name in ('other.gguf', 'official.gguf', 'server.exe', 'projector.gguf'):
            (self.root / name).write_bytes(b'fixture')
        self.row = dict(id='other', label='Other', gguf='other.gguf', runtime='server.exe',
                        sha256=hashlib.sha256(b'fixture').hexdigest(), verified=True, enabled=True,
                        compatibility='prism-b12178-anima-v1', mtp=False, vision=True,
                        projector='projector.gguf', estimated_vram_mb=10000, offload_layers=66)
        self.write_registry()
        self.enterContext(patch.object(models, 'PROJECT', self.root))
        self.enterContext(patch.object(models, 'REGISTRY', self.root / 'config/anima_models.json'))
        self.enterContext(patch('backend.core.config.PROJECT', self.root))

    def write(self, name, value):
        (self.root / name).write_text(json.dumps(value), encoding='utf-8')

    def write_registry(self):
        self.write('config/anima_models.json', dict(default_model='other', models=[self.row]))

    def test_approval_capabilities_and_no_public_paths(self):
        self.assertEqual(models.resolve('other', vision=True, verify=True)['path'], self.root / 'other.gguf')
        public = models.public_config()
        self.assertTrue(public['models'][0]['available'])
        self.assertNotIn(str(self.root), json.dumps(public))
        self.row['verified'] = False
        self.write_registry()
        with self.assertRaisesRegex(ValueError, 'not approved'):
            models.resolve('other')
        self.assertFalse(models.public_config()['models'][0]['available'])

    def test_hash_cache_invalidated_and_unknown_rejected(self):
        models.resolve('other', verify=True)
        (self.root / 'other.gguf').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            models.resolve('other', verify=True)
        with self.assertRaisesRegex(ValueError, 'Unknown'):
            models.resolve('unregistered')

    def test_unapproved_runtime_path_escape_and_vision_rejected(self):
        for key, value in [('runtime', 'unapproved.exe'), ('gguf', '../outside.gguf'), ('vision', False)]:
            original = self.row[key]
            self.row[key] = value
            self.write_registry()
            with self.assertRaises(ValueError):
                models.resolve('other', vision=True)
            self.row[key] = original

    def runtime(self):
        manager = Manager(lambda: dict(model='alias', auto_unload=False, idle_timeout_minutes=15),
                          lambda: self.root / 'projector.gguf', watch=False)
        manager._own['bonsai_status'] = 'ACTIVE'
        self.write('server-state.json', dict(model=str(self.root / 'official.gguf'), runtime=str(self.root / 'server.exe'),
                   projector=str(self.root / 'projector.gguf'), context=16384, mtp=True,
                   pid=12, launch_to_health_seconds=1))
        self.enterContext(patch('backend.services.runtime.RESULTS', self.root))
        self.enterContext(patch.object(manager, 'refresh'))
        self.enterContext(patch('backend.services.runtime.metrics', return_value=dict(requests_processing=0, requests_deferred=0)))
        self.enterContext(patch('backend.services.runtime.gpu', return_value={}))
        return manager

    def test_same_model_reused_without_restart(self):
        manager = self.runtime()
        with patch('backend.services.runtime.ps') as ps:
            with manager.lease():
                self.assertEqual(manager.busy, 1)
            ps.assert_not_called()
        self.assertEqual(manager.busy, 0)

    def test_busy_or_unknown_slot_never_stopped(self):
        manager = self.runtime()
        for state in ({}, dict(requests_processing=1), dict(requests_deferred=1)):
            with patch('backend.services.runtime.metrics', return_value=state), patch('backend.services.runtime.ps') as ps:
                with self.assertRaises(ValueError):
                    with manager.lease(model_id='other'):
                        self.fail('busy slot yielded')
                ps.assert_not_called()
        self.assertFalse(manager.leases)
        self.assertEqual(manager.busy, 0)

    def test_switch_failure_restores_previous_and_releases_lease(self):
        manager = self.runtime()
        def process(script, *args):
            if script == 'release_vram.ps1':
                manager._own['bonsai_status'] = 'OFF'
                return '{}'
            if '-ModelId' in args:
                raise RuntimeError('fixture startup failed')
            manager._own['bonsai_status'] = 'ACTIVE'
        with patch('backend.services.runtime.ps', side_effect=process) as ps:
            with self.assertRaisesRegex(RuntimeError, 'switch failed'):
                with manager.lease(model_id='other'):
                    self.fail('failed startup yielded')
        self.assertEqual(len(ps.call_args_list), 3)
        self.assertTrue(manager.active())
        self.assertFalse(manager.leases)
        self.assertEqual(manager.busy, 0)

    def test_switch_then_normal_chat_restores_official(self):
        manager = self.runtime()
        def process(script, *args):
            if script == 'release_vram.ps1':
                manager._own['bonsai_status'] = 'OFF'
                return '{}'
            selected = '-ModelId' in args
            state = models.read(self.root / 'server-state.json')
            state.update(model=str(self.root / ('other.gguf' if selected else 'official.gguf')),
                         model_id='other' if selected else 'official.gguf', mtp=not selected)
            self.write('server-state.json', state)
            manager._own['bonsai_status'] = 'ACTIVE'
        with patch('backend.services.runtime.ps', side_effect=process) as ps:
            with manager.lease(model_id='other'): pass
            with manager.lease(model_id='other'): pass
            self.assertEqual(ps.call_count, 2)
            with manager.lease(): pass
            self.assertEqual(ps.call_count, 4)
        self.assertTrue(manager.active())

    def test_manual_start_cannot_switch_an_active_lease(self):
        manager = self.runtime()
        manager.busy = 1
        with patch('backend.services.runtime.ps') as ps:
            with self.assertRaisesRegex(ValueError, 'active leases'):
                manager.start()
            ps.assert_not_called()


class CompletionFacadeTests(TestCase):
    def test_text_passes_selected_model_and_preserves_legacy_call(self):
        from backend.public.workbench import complete_text
        import workbench
        manager = object()
        with patch.object(workbench, 'completion', return_value={'output': 'ok'}) as complete:
            complete_text(manager, 'prompt', 'system', model_id='approved')
            self.assertEqual(complete.call_args.kwargs['model_id'], 'approved')
            complete_text(manager, 'prompt', 'system')
            self.assertNotIn('model_id', complete.call_args.kwargs)

    def test_image_passes_selected_model_and_removes_only_own_temp(self):
        from backend.public.workbench import complete_image
        from backend.services.storage import storage
        import workbench
        paths = []
        def complete(manager, prompt, system, image, **options):
            self.assertEqual(options['model_id'], 'approved')
            self.assertEqual(image.read_bytes(), b'fixture')
            paths.append(image)
            return {'output': 'ok'}
        with TemporaryDirectory() as folder, patch.object(storage, 'root', return_value=Path(folder)), \
                patch.object(workbench, 'completion', side_effect=complete):
            self.assertEqual(complete_image(object(), 'prompt', 'system', b'fixture', model_id='approved')['output'], 'ok')
            self.assertFalse(paths[0].exists())
