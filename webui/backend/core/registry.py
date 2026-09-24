"""Discover trusted feature manifests, isolate errors and resolve dependencies."""
from collections import defaultdict
from dataclasses import dataclass, field
import importlib.util
import json
from pathlib import Path
import re
import sys

SECTIONS = {'ai', 'image_video', 'library', 'comfyui', 'system'}
FIELDS = {'id', 'version', 'manifest_version', 'name', 'section', 'order', 'page_route',
          'frontend', 'api_prefix', 'backend_entry', 'vram', 'operations', 'provides',
          'requires', 'optional', 'default_enabled'}


@dataclass
class Feature:
    manifest: dict
    source: Path
    enabled: bool
    errors: list = field(default_factory=list)

    @property
    def id(self):
        return self.manifest['id']

    @property
    def status(self):
        return 'invalid' if self.errors else 'enabled' if self.enabled else 'disabled'


class Registry:
    def __init__(self, project, directory=None, overrides=None):
        self.project = Path(project).resolve()
        self.directory = Path(directory or self.project / 'features').resolve()
        self.features = []
        self.errors = []
        self.overrides = overrides or {}

    def entry(self, value):
        if not isinstance(value, str) or not value:
            raise ValueError('Entry must be a non-empty relative path')
        path = (self.project / value).resolve()
        if Path(value).is_absolute() or not path.is_relative_to(self.project) or not path.is_file():
            raise ValueError('Missing or unsafe entry: ' + value)
        return path

    def validate(self, m):
        if not isinstance(m, dict) or not FIELDS <= m.keys():
            raise ValueError('Incomplete manifest')
        if not isinstance(m['id'], str) or not re.fullmatch('[a-z][a-z0-9_]*', m['id']):
            raise ValueError('Invalid feature ID')
        if type(m['manifest_version']) is not int or m['manifest_version'] != 1:
            raise ValueError('Unsupported manifest version')
        if not isinstance(m['version'], str) or not re.fullmatch(r'\d+\.\d+\.\d+', m['version']):
            raise ValueError('Invalid feature version')
        if not isinstance(m['name'], str) or not m['name']:
            raise ValueError('Invalid name')
        if m['section'] not in SECTIONS or type(m['order']) is not int:
            raise ValueError('Invalid section/order')
        if type(m['default_enabled']) is not bool or type(self.overrides.get(m['id'], True)) is not bool:
            raise ValueError('Enabled status must be boolean')
        for key in ('requires', 'optional', 'provides'):
            if not isinstance(m[key], list) or not all(isinstance(x, str) for x in m[key]):
                raise ValueError('Invalid ' + key)
        for key in ('page_route', 'api_prefix'):
            if not isinstance(m[key], str) or not re.fullmatch(r'/[a-z0-9_/-]+', m[key]):
                raise ValueError('Invalid ' + key)
        if not m['api_prefix'].startswith('/api/') or m['vram'] not in ('none', 'conditional', 'required'):
            raise ValueError('Invalid API prefix/VRAM')
        if not isinstance(m['operations'], dict):
            raise ValueError('Invalid operations')
        for op in m['operations'].values():
            if not isinstance(op, dict) or op.get('vram') not in ('none', 'conditional', 'required'):
                raise ValueError('Invalid operation metadata')
            if op.get('runtime') is not None and not isinstance(op['runtime'], str):
                raise ValueError('Invalid runtime capability')
        if self.entry(m['backend_entry']).suffix != '.py':
            raise ValueError('Backend entry must be Python')
        front = m['frontend']
        if not isinstance(front, dict) or not {'entry', 'style', 'template'} <= front.keys():
            raise ValueError('Invalid frontend metadata')
        for key in ('entry', 'style', 'template'):
            values = front[key] if isinstance(front[key], list) else [front[key]]
            for value in values:
                if value is not None:
                    self.entry(value)

    def discover(self):
        self.features = []
        self.errors = []
        for source in sorted(self.directory.glob('*/feature.json')):
            try:
                if not source.resolve().is_relative_to(self.directory):
                    raise ValueError('Manifest outside trusted root')
                m = json.loads(source.read_text(encoding='utf-8-sig'))
                self.validate(m)
                self.features.append(Feature(m, source, self.overrides.get(m['id'], m['default_enabled'])))
            except Exception as exc:
                self.errors.append({'source': str(source), 'error': str(exc)})
        for key in ('id', 'page_route', 'api_prefix'):
            groups = defaultdict(list)
            for feature in self.features:
                groups[feature.manifest[key]].append(feature)
            for value, items in groups.items():
                if len(items) > 1:
                    for feature in items:
                        feature.errors.append('Duplicate ' + key + ': ' + value)
        known = {f.id: f for f in self.features}
        for ident in self.overrides.keys() - known.keys():
            self.errors.append({'source': 'config/features.json', 'error': 'Unknown feature override: ' + ident})
        for feature in self.features:
            missing = set(feature.manifest['requires']) - known.keys()
            if missing:
                feature.errors.append('Missing dependencies: ' + ', '.join(sorted(missing)))
        # Detect cycles even among disabled manifests, without importing entrypoints.
        visiting, visited = [], set()
        def visit(ident):
            if ident in visiting:
                for cyclic in visiting[visiting.index(ident):]:
                    known[cyclic].errors.append('Dependency cycle: ' + ' -> '.join(visiting + [ident]))
                return
            if ident in visited or ident not in known:
                return
            visiting.append(ident)
            for dep in known[ident].manifest['requires']:
                visit(dep)
            visiting.pop()
            visited.add(ident)
        for ident in known:
            visit(ident)
        self.propagate()
        return self

    def propagate(self):
        known = {f.id: f for f in self.features}
        changed = True
        while changed:
            changed = False
            for feature in self.features:
                if feature.status != 'enabled':
                    continue
                if any(dep not in known or known[dep].status != 'enabled' for dep in feature.manifest['requires']):
                    feature.errors.append('Required dependency disabled or invalid')
                    changed = True

    def ordered(self):
        pending = {f.id: f for f in self.features if f.status == 'enabled'}
        result = []
        while pending:
            ready = sorted((f for f in pending.values() if not set(f.manifest['requires']) & pending.keys()),
                           key=lambda f: (f.manifest['order'], f.id))
            if not ready:
                raise ValueError('Unresolved dependency cycle')
            for feature in ready:
                result.append(feature)
                del pending[feature.id]
        return result

    def register(self, context, table):
        for feature in self.ordered():
            self.propagate()
            if feature.status != 'enabled':
                continue
            try:
                spec = importlib.util.spec_from_file_location('maru_feature_' + feature.id,
                    self.entry(feature.manifest['backend_entry']),
                    submodule_search_locations=[str(self.entry(feature.manifest['backend_entry']).parent)])
                module = importlib.util.module_from_spec(spec)
                sys.modules[spec.name] = module
                spec.loader.exec_module(module)
                routes = tuple(module.routes(context))
                table.register(feature.id, routes)
            except Exception as exc:
                feature.errors.append('Registration failed: ' + str(exc))
        self.propagate()

    def public(self, capabilities):
        result = []
        for feature in sorted(self.features, key=lambda f: (f.manifest['order'], f.id)):
            m = feature.manifest
            operations = {}
            for name, op in m['operations'].items():
                available = feature.status == 'enabled' and (not op.get('runtime') or capabilities.get(op['runtime'], False))
                operations[name] = dict(op, available=available,
                    reason=None if available else feature.status if feature.status != 'enabled' else 'runtime_unavailable')
            result.append(dict(m, status=feature.status, enabled=feature.enabled, errors=feature.errors,
                               operations=operations))
        return {'features': result, 'validation_errors': self.errors, 'restart_required_for_changes': True}
