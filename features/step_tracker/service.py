"""Preview-before-apply YAML workflow and runtime status policy."""
import hashlib
import json
import os
from pathlib import Path
import threading

import yaml

from .definitions import ID, digest, differences, parse
from .repository import Repository


class Service:
    def __init__(self, database, root):
        self.repository = Repository(database)
        self.root = Path(root).resolve()
        self.lock = threading.RLock()

    def _existing(self, kind, value):
        if kind == 'project':
            return self.repository.project(value['project']['id'])
        step = value['step']
        return self.repository.step(step['project_id'], step['id'])

    def preview(self, kind, text, path, pending_projects=frozenset()):
        value = parse(text, kind)
        existing = self._existing(kind, value)
        ident = value['project']['id'] if kind == 'project' else value['step']['id']
        project_id = ident if kind == 'project' else value['step']['project_id']
        revision = digest(value, kind)
        conflicts = []
        if kind == 'step' and not self.repository.project(project_id) and project_id not in pending_projects:
            conflicts.append('Project is not registered: ' + project_id)
        if kind == 'step' and not existing and value['step'].get('status') in ('VERIFY', 'DONE'):
            conflicts.append('New steps cannot begin as VERIFY or DONE')
        if existing and existing['definition_path'] != path and not path.startswith('project_control/imports/'):
            conflicts.append('Definition path differs from registered source: ' + existing['definition_path'])
        action = 'CONFLICT' if conflicts else 'ADD' if not existing else 'NO_CHANGE' if existing['definition_hash'] == revision else 'UPDATE'
        runtime_status = existing['status'] if existing else None
        yaml_status = value[kind].get('status', 'ACTIVE' if kind == 'project' else 'TODO')
        status_conflict = bool(runtime_status and runtime_status != yaml_status)
        delta = differences(existing['definition'], value, kind) if existing else []
        state_hash = existing['definition_hash'] if existing else None
        fingerprint = hashlib.sha256(json.dumps([kind, path, revision, state_hash, action], ensure_ascii=False).encode()).hexdigest()
        return dict(kind=kind, id=ident, project_id=project_id, path=path, action=action,
                    changes=delta, conflicts=conflicts, yaml_status=yaml_status, runtime_status=runtime_status,
                    status_conflict=status_conflict, message='Definition status differs from runtime status' if status_conflict else '',
                    definition_hash=revision, current_hash=state_hash, fingerprint=fingerprint)

    def _put(self, kind, value, path):
        if kind == 'project':
            return self.repository.put_project(value, path)
        return self.repository.put_step(value, path)

    def import_preview(self, kind, text, filename):
        if kind not in ('project', 'step'):
            raise ValueError('Invalid import kind')
        if not isinstance(filename, str) or not filename.lower().endswith(('.yaml', '.yml')):
            raise ValueError('Choose a YAML file')
        value = parse(text, kind)
        project_id = value['project']['id'] if kind == 'project' else value['step']['project_id']
        leaf = 'project.yaml' if kind == 'project' else value['step']['id'] + '.yaml'
        path = (Path('project_control/imports') / project_id / leaf).as_posix()
        return self.preview(kind, text, path)

    def import_apply(self, kind, text, filename, fingerprint):
        with self.lock:
            preview = self.import_preview(kind, text, filename)
            if preview['fingerprint'] != fingerprint:
                raise ValueError('Preview is stale; preview again')
            if preview['action'] == 'CONFLICT':
                raise ValueError('; '.join(preview['conflicts']))
            if preview['action'] == 'NO_CHANGE':
                return preview
            path = self.root / preview['path']
            path.parent.mkdir(parents=True, exist_ok=True)
            # Keep a portable copy of uploaded YAML. Existing source files remain untouched.
            temporary = path.with_suffix('.yaml.tmp')
            temporary.write_text(text, encoding='utf-8')
            try:
                self._put(kind, parse(text, kind), preview['path'])
                os.replace(temporary, path)
            finally:
                temporary.unlink(missing_ok=True)
            return self.preview(kind, text, preview['path'])

    def _sync_files(self):
        control = self.root / 'project_control'
        paths = [control / 'project.yaml']
        steps = control / 'steps'
        if steps.exists():
            paths += sorted(steps.rglob('*.yaml'))
            paths += sorted(steps.rglob('*.yml'))
        imports = control / 'imports'
        if imports.exists():
            paths += sorted(imports.rglob('*.yaml'))
            paths += sorted(imports.rglob('*.yml'))
        if len(paths) > 200:
            raise ValueError('Too many YAML definitions (limit 200)')
        result = []
        for path in paths:
            if path.is_file() and path.resolve().is_relative_to(control.resolve()):
                kind = 'project' if path.name == 'project.yaml' else 'step'
                result.append((kind, path.relative_to(self.root).as_posix(), path.read_text(encoding='utf-8-sig')))
        return result

    def sync_preview(self):
        entries = []
        files = self._sync_files()
        pending = set()
        for kind, path, text in files:
            if kind == 'project':
                try:
                    pending.add(parse(text, 'project')['project']['id'])
                except ValueError:
                    pass
        for kind, path, text in files:
            try:
                entries.append(self.preview(kind, text, path, pending))
            except ValueError as exc:
                entries.append(dict(kind=kind, path=path, action='CONFLICT', conflicts=[str(exc)]))
        identities = {}
        for entry in entries:
            if entry.get('id'):
                identities.setdefault((entry['kind'], entry['project_id'], entry['id']), []).append(entry)
        for group in identities.values():
            if len(group) > 1:
                for entry in group:
                    entry['action'] = 'CONFLICT'
                    entry['conflicts'].append('Multiple YAML files define the same Project/Step ID')
        return entries

    def sync_apply(self, approvals):
        if not isinstance(approvals, list) or len(approvals) > 200:
            raise ValueError('Preview approvals required')
        with self.lock:
            files = {path: (kind, text) for kind, path, text in self._sync_files()}
            approved = {item.get('path'): item.get('fingerprint') for item in approvals if isinstance(item, dict)}
            if len(approved) != len(approvals) or set(approved) - files.keys():
                raise ValueError('Invalid approval list')
            pending = set()
            for path in approved:
                kind, text = files[path]
                if kind == 'project':
                    try:
                        pending.add(parse(text, 'project')['project']['id'])
                    except ValueError:
                        pass
            # Project first, then steps. Verify every fingerprint before writing.
            ordered = sorted(approved, key=lambda path: (files[path][0] != 'project', path))
            previews = []
            identities = set()
            for path in ordered:
                kind, text = files[path]
                entry = self.preview(kind, text, path, pending)
                identity = (kind, entry['project_id'], entry['id'])
                if identity in identities:
                    raise ValueError('Multiple approved YAML files define the same Project/Step ID')
                identities.add(identity)
                if entry['fingerprint'] != approved[path]:
                    raise ValueError('Preview is stale: ' + path)
                if entry['action'] == 'CONFLICT':
                    raise ValueError('; '.join(entry['conflicts']))
                previews.append(entry)
            applied = []
            for entry in previews:
                kind, text = files[entry['path']]
                if entry['action'] != 'NO_CHANGE':
                    self._put(kind, parse(text, kind), entry['path'])
                applied.append(dict(entry, applied=entry['action'] in ('ADD', 'UPDATE')))
            return applied

    def create_project(self, fields):
        ident = str(fields.get('id', '')).strip()
        if not ID.fullmatch(ident):
            raise ValueError('Invalid project ID')
        if not all(isinstance(fields.get(key), str) and fields[key].strip()
                   for key in ('name', 'root_path', 'branch', 'owner', 'planner', 'implementer')):
            raise ValueError('Name, root, branch, owner, planner and implementer are required')
        value = dict(project=dict(id=ident, name=fields.get('name'), description=fields.get('description', ''), status='ACTIVE'),
                     root=dict(path=fields.get('root_path')),
                     repository=dict(type='git', branch=fields.get('branch')),
                     actors=dict(owner=[fields.get('owner')], planners=[fields.get('planner')],
                                 implementers=[fields.get('implementer')], local_ai=[]),
                     status_policy=dict(implementation_complete='VERIFY', accepted_complete='DONE'),
                     knowledge=dict(raw_sources=[], auto_accept=False),
                     shared_knowledge=dict(enabled=False, google_drive_sync=False))
        text = yaml.safe_dump(value, allow_unicode=True, sort_keys=False)
        preview = self.import_preview('project', text, 'project.yaml')
        if preview['action'] != 'ADD':
            raise ValueError('Project already exists')
        return self.import_apply('project', text, 'project.yaml', preview['fingerprint'])

    def snapshot(self, project_id, step_id):
        row = self.repository.step(project_id, step_id)
        if not row:
            raise ValueError('Step not found')
        result = row['result'] or {}
        content = dict(definition=row['definition'], runtime=dict(status=row['status'], branch=row['branch'],
            start_commit=row['start_commit'], result_commit=row['result_commit'], definition_version=row['definition_version'],
            result_summary=result.get('execution_summary') or result.get('result'),
            created_at=row['created_at'], started_at=row['started_at'], verified_at=row['verified_at'],
            completed_at=row['completed_at'], updated_at=row['updated_at']))
        folder = self.root / 'project_control' / 'snapshots' / project_id
        folder.mkdir(parents=True, exist_ok=True)
        filename = step_id + '.' + row['status'].lower() + '.yaml'
        path = folder / filename
        temporary = path.with_suffix('.yaml.tmp')
        temporary.write_text(yaml.safe_dump(content, allow_unicode=True, sort_keys=False), encoding='utf-8')
        os.replace(temporary, path)
        return {'path': path.relative_to(self.root).as_posix(), 'snapshot': content}
