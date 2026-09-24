"""Isolated registry/transport/injection checks. Run with PYTHONPATH=webui."""
from data_fixture import migrate
import ast
import hashlib
import http.server
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import urllib.request
import urllib.error

from backend.core.registry import Registry
from backend.core.routing import Route, RouteTable
from backend.transport.http import Handler
from backend.services.database import DatabaseFactory
from backend.repositories.chat import ChatRepository

PROJECT = Path(__file__).resolve().parents[1]


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='maru-registry-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def manifest(self, ident='good', **changes):
        folder = self.root / 'features' / ident
        folder.mkdir(parents=True, exist_ok=True)
        entry = folder / 'backend.py'
        entry.write_text("from backend.core.routing import Route\ndef routes(context):\n"
                         f"    return [Route('GET', '/api/{ident}', lambda b,p: {{'message':'Architecture Test OK'}})]\n",
                         encoding='utf-8')
        m = dict(id=ident, version='1.0.0', manifest_version=1, name=ident, section='system', order=0,
                 page_route='/' + ident, frontend=dict(entry=None, style=[], template=None),
                 api_prefix='/api/' + ident, backend_entry=str(entry.relative_to(self.root)),
                 vram='none', operations={'read': {'vram':'none'}, 'analyze':{'vram':'required','runtime':'bonsai'}},
                 provides=[ident], requires=[], optional=[], default_enabled=True)
        m.update(changes)
        (folder / 'feature.json').write_text(json.dumps(m), encoding='utf-8')
        return m

    def registry(self, **kwargs):
        return Registry(self.root, **kwargs).discover()

    def test_validation_isolates_bad_features(self):
        self.manifest()
        for ident, changes in [('version', {'manifest_version':2}), ('section', {'section':'invalid'}),
                               ('entry', {'backend_entry':'missing.py'}), ('enabled', {'default_enabled':'yes'}),
                               ('outside', {'backend_entry':'../outside.py'})]:
            self.manifest(ident, **changes)
        registry = self.registry()
        self.assertEqual([f.id for f in registry.ordered()], ['good'])
        self.assertEqual(len(registry.errors), 5)

    def test_malformed_json_and_core_route_collision(self):
        self.manifest('broken')
        (self.root/'features/broken/feature.json').write_text('{broken', encoding='utf-8')
        self.manifest('good')
        registry, table = self.registry(), RouteTable()
        table.register('core', [Route('GET', '/api/good', lambda b,p: {'core':True})])
        registry.register(SimpleNamespace(), table)
        self.assertEqual(len(registry.errors), 1)
        self.assertEqual(registry.features[0].status, 'invalid')
        self.assertEqual(table.resolve('GET', '/api/good')[1].handler({}, ()), {'core':True})

    def test_duplicates_are_not_order_dependent(self):
        for key in ('id', 'page_route', 'api_prefix'):
            with self.subTest(key=key):
                first = self.manifest('one')
                self.manifest('two', **{key:first[key]})
                self.manifest('independent')
                registry = self.registry()
                self.assertEqual([f.id for f in registry.ordered()], ['independent'])

    def test_cycle_missing_and_disabled_dependencies(self):
        self.manifest('a', requires=['b'])
        self.manifest('b', requires=['a'])
        self.manifest('missing', requires=['absent'])
        self.manifest('off')
        self.manifest('consumer', requires=['off'])
        self.manifest('optional', optional=['off'])
        registry = self.registry(overrides={'off':False})
        self.assertEqual([f.id for f in registry.ordered()], ['optional'])
        self.assertTrue(all(any('cycle' in e for e in f.errors) for f in registry.features if f.id in ('a','b')))

    def test_disable_keeps_data_and_does_not_import_entry(self):
        self.manifest('off')
        entry = self.root / 'features/off/backend.py'
        entry.write_text("raise RuntimeError('must not import disabled entry')", encoding='utf-8')
        data = self.root / 'precious.db'
        data.write_bytes(b'existing data')
        before = data.read_bytes()
        registry = self.registry(overrides={'off':False})
        table = RouteTable()
        registry.register(SimpleNamespace(), table)
        self.assertIsNone(table.resolve('GET', '/api/off'))
        self.assertEqual(registry.features[0].status, 'disabled')
        self.assertEqual(data.read_bytes(), before)

    def test_runtime_unavailable_is_not_disabled(self):
        self.manifest()
        feature = self.registry().public({'bonsai':False})['features'][0]
        self.assertEqual(feature['status'], 'enabled')
        self.assertTrue(feature['operations']['read']['available'])
        self.assertEqual(feature['operations']['analyze']['reason'], 'runtime_unavailable')

    def test_registration_failure_blocks_dependents_only(self):
        self.manifest('bad')
        (self.root / 'features/bad/backend.py').write_text('raise RuntimeError("bad entry")', encoding='utf-8')
        self.manifest('dependent', requires=['bad'])
        self.manifest('good')
        registry = self.registry()
        table = RouteTable()
        registry.register(SimpleNamespace(), table)
        self.assertIsNotNone(table.resolve('GET', '/api/good'))
        self.assertIsNone(table.resolve('GET', '/api/dependent'))

    def test_central_change_and_real_http(self):
        central = [PROJECT/'webui/app.py', *list((PROJECT/'webui/backend').rglob('*.py'))]
        before = {f:hashlib.sha256(f.read_bytes()).hexdigest() for f in central}
        self.manifest('architecture_test_feature')
        registry = self.registry()
        table = RouteTable()
        registry.register(SimpleNamespace(), table)
        table.freeze()
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        server.application = SimpleNamespace(routes=table, runtime=SimpleNamespace(last_error=None))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        with patch('backend.transport.http.config', return_value={'webui_port':server.server_port}):
            thread.start()
            try:
                base = f'http://127.0.0.1:{server.server_port}'
                with urllib.request.urlopen(base + '/api/architecture_test_feature') as response:
                    self.assertEqual(json.load(response)['message'], 'Architecture Test OK')
                for headers in ({'Host':'evil.example'}, {'Origin':'http://evil.example'}):
                    with self.assertRaises(urllib.error.HTTPError) as error:
                        urllib.request.urlopen(urllib.request.Request(base + '/api/architecture_test_feature', headers=headers))
                    self.assertEqual(error.exception.code, 403)
            finally:
                server.shutdown()
                server.server_close()
                thread.join()
        self.assertEqual(before, {f:hashlib.sha256(f.read_bytes()).hexdigest() for f in central})

    def test_repository_with_isolated_factory(self):
        factory = DatabaseFactory(self.root/'chat.db')
        repository = ChatRepository(factory.connect)
        migrate(factory.path,chat=True)
        repository.initialize()
        repository.create('test-chat', 'general')
        repository.save_message('test-chat', 'user', 'hello')
        repository.save_message('test-chat', 'assistant', 'world', {'checked':True})
        self.assertEqual(repository.get_chat('test-chat')['messages'][1]['meta'], {'checked':True})
        self.assertEqual(repository.list()[0]['title'], 'hello')
        self.assertEqual(len(repository.recent_messages('test-chat', {'max_history_messages':4,'max_history_characters':100})), 2)

    def test_feature_local_relative_import(self):
        self.manifest('local_module')
        folder = self.root / 'features/local_module'
        (folder/'service.py').write_text('def result(): return {"ok": True}\n', encoding='utf-8')
        (folder/'backend.py').write_text('from .service import result\nfrom backend.core.routing import Route\n'
            'def routes(context): return [Route("GET", "/api/local_module", lambda b,p: result())]\n', encoding='utf-8')
        registry, table = self.registry(), RouteTable()
        registry.register(SimpleNamespace(), table)
        self.assertEqual(table.resolve('GET', '/api/local_module')[1].handler({}, ()), {'ok':True})

    def test_dependency_rules(self):
        violations = []
        for root in (PROJECT/'webui', PROJECT/'features'):
            for source in root.rglob('*.py'):
                text = source.read_text(encoding='utf-8-sig')
                for node in ast.walk(ast.parse(text)):
                    if isinstance(node, ast.Import) and any(a.name == 'app' for a in node.names):
                        violations.append(str(source))
                    if isinstance(node, ast.ImportFrom) and node.module == 'app':
                        violations.append(str(source))
                # Pre-existing standalone CPU workers: explicit Stage 5 compatibility debt.
                if source.name not in ('wd14_worker.py', 'background_worker.py'):
                    self.assertNotIn('sys.path.', text, str(source))
        self.assertEqual(violations, [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
