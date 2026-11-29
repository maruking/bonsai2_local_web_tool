"""Composition only: config, connections, services, registry, routes and servers."""
from dataclasses import dataclass, field
import http.server
import json
import os
import secrets
import threading
import time
from backend.core import config as settings
from backend.core.registry import Registry
from backend.core.routing import RouteTable
from backend.core.system_routes import routes as system_routes
from backend.adapters import platform
from backend.compatibility.legacy import LegacyDependencies, LegacyService
from backend.repositories.chat import ChatRepository
from backend.services.database import DatabaseFactory
from backend.services.chat import ChatService
from backend.services.runtime import Manager
from backend.transport.http import Handler
from backend.transport.alias import AliasProxy
from backend.compatibility.monitor import load_monitor


@dataclass
class Application:
    runtime: object
    registry: Registry
    dependencies: LegacyDependencies
    chat: ChatService
    jobs: object = None
    resources: object = None
    search: object = None
    routes: RouteTable = field(default_factory=RouteTable)
    shutdown_token: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    _legacy: dict = field(default_factory=dict)
    capability_providers: dict = field(default_factory=dict)
    public_services: dict = field(default_factory=dict)

    def require_feature(self, ident):
        if not any(f.id == ident and f.status == 'enabled' for f in self.registry.features):
            raise ValueError('Required feature unavailable: ' + ident)

    def legacy(self, name, initialize=False):
        if name not in self._legacy:
            self._legacy[name] = LegacyService(name, self.dependencies, initialize)
        return self._legacy[name]

    def feature_status(self):
        # Runtime availability is separate from feature enabled/disabled state.
        try:
            capabilities = {'bonsai': self.runtime.active()}
        except Exception:
            capabilities = {'bonsai': False}
        for name, provider in self.capability_providers.items():
            try:
                capabilities[name] = bool(provider())
            except Exception:
                capabilities[name] = False
        return self.registry.public(capabilities)


def build_application(*, runtime=None, registry=None, initialize=True):
    settings.config()
    settings.DATA.mkdir(parents=True, exist_ok=True)
    settings.RESULTS.mkdir(parents=True, exist_ok=True)
    from backend.services.storage import storage
    def projector():
        cfg = json.loads((settings.PROJECT / 'config/workbench.json').read_text(encoding='utf-8'))
        return storage.root('model_runtime') / cfg['projector']
    runtime = runtime or Manager(settings.config, projector)
    repository = ChatRepository(DatabaseFactory(settings.DB).connect)
    if initialize:
        from backend.services.migrations import MigrationRunner, discover
        from backend.services.storage import storage
        MigrationRunner(DatabaseFactory(storage.root('shared_data')/'maru_workbench.db'), discover(settings.PROJECT, shared=True, database='shared')).require_current()
        if settings.LEGACY_CHAT_DB.exists():
            with DatabaseFactory(settings.DB).connect() as con:
                if not con.execute("SELECT 1 FROM chat_import_state WHERE id='legacy_chat'").fetchone():raise RuntimeError('Explicit Chat integration required: scripts/integrate_chat.py --apply')
        repository.initialize()
    chat = ChatService(repository, runtime, settings.config, settings.presets,
        lambda: json.loads((settings.PROJECT / 'config/tower-schema.json').read_text(encoding='utf-8')))
    registry = registry or Registry(settings.PROJECT, overrides=settings.feature_overrides()).discover()
    dependencies = LegacyDependencies(settings.config, platform.gpu, platform.metrics, platform.FLAGS, load_monitor())
    from backend.services.jobs import JobService
    from backend.services.gpu_resources import ResourceManager
    from backend.services.assets import AssetService
    from backend.services.storage import storage
    config=json.loads((settings.PROJECT/'config/services/jobs.json').read_text(encoding='utf-8'))
    resources=ResourceManager(config)
    resources.runtime=runtime if isinstance(runtime,Manager) else None
    if isinstance(runtime,Manager):runtime.resources=resources
    database=DatabaseFactory(storage.root('shared_data')/'maru_workbench.db')
    jobs=JobService(database,resources,config,AssetService(database) if initialize else None)
    from backend.services.search import SearchService
    context = Application(runtime, registry, dependencies, chat,jobs,resources,SearchService())
    context.routes.register('core', system_routes(context))
    registry.register(context, context.routes)
    context.routes.freeze()
    return context


def main():
    context = build_application()
    cfg = settings.config()
    server = http.server.ThreadingHTTPServer((cfg['webui_host'], cfg['webui_port']), Handler)
    server.application = context
    server.daemon_threads = True
    context.jobs.start()
    alias = None
    try:
        try:
            alias = http.server.ThreadingHTTPServer(('127.0.0.1', 80), AliasProxy)
            alias.daemon_threads = True
            threading.Thread(target=alias.serve_forever, daemon=True).start()
        except OSError as exc:
            with (settings.DATA / 'alias-proxy.log').open('a', encoding='utf-8') as stream:
                stream.write(f'Port 80 unavailable: {exc}\n')
        state = dict(pid=os.getpid(), port=cfg['webui_port'], shutdown_token=context.shutdown_token,
                     version=settings.VERSION, started_at=time.time(), python=os.path.abspath(os.sys.executable))
        settings.STATE.write_text(json.dumps(state, indent=2), encoding='utf-8')
        (settings.RESULTS / 'feature-registry.json').write_text(
            json.dumps(context.registry.public({}), ensure_ascii=False, indent=2), encoding='utf-8')
        server.serve_forever(poll_interval=0.2)
    finally:
        context.jobs.stop()
        context.runtime.done.set()
        if alias:
            alias.shutdown()
            alias.server_close()
        server.server_close()
