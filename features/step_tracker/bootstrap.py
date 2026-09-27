"""Explicit project bootstrap: real root files, versioned template and local Git only."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit

import yaml

from .definitions import ACTORS, ID, parse


def sha(data):
    return hashlib.sha256(data).hexdigest() if data is not None else None


def file_bytes(path):
    return path.read_bytes() if path.is_file() else None


def git(*args, cwd, check=False):
    result = subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True,
                            timeout=8, check=False)
    if check and result.returncode:
        raise ValueError('Git command failed: ' + result.stderr.strip()[:300])
    return result.stdout.strip() if result.returncode == 0 else None


def remote_url(value):
    if not isinstance(value, str) or len(value) > 500 or any(c.isspace() for c in value) or value.startswith('-'):
        raise ValueError('Invalid Git remote URL')
    if not value:
        return ''
    if value.startswith('git@') and ':' in value[4:]:
        return value
    parsed = urlsplit(value)
    if parsed.scheme not in ('https', 'http', 'ssh') or not parsed.hostname or parsed.password:
        raise ValueError('Remote must be an HTTP(S), SSH or git@ URL without embedded credentials')
    if parsed.scheme in ('https', 'http') and parsed.username:
        raise ValueError('Do not store credentials in the remote URL')
    return value


class ProjectBootstrap:
    def __init__(self, repository, workbench_root, template_root=None):
        self.repository = repository
        self.workbench_root = Path(workbench_root).resolve()
        config = Path(template_root or Path(__file__).resolve().parents[2]) / 'config' / 'project_templates'
        self.manifest = json.loads((config / 'template.json').read_text(encoding='utf-8'))
        if self.manifest['id'] != 'common-ai-development' or self.manifest['output_path'] != 'AGENTS.md':
            raise ValueError('Unsupported AGENTS template manifest')
        self.content = (config / self.manifest['source']).read_bytes()
        self.version = self.manifest['version']

    def root(self, path):
        if not isinstance(path, str) or not path.strip():
            raise ValueError('Project root path required')
        candidate = Path(path).expanduser()
        if not candidate.is_absolute() or candidate.is_symlink():
            raise ValueError('Project root must be an absolute real directory')
        resolved = candidate.resolve()
        if resolved.exists() and not resolved.is_dir():
            raise ValueError('Project root is not a directory')
        return resolved

    def definition_path(self, root):
        path = root / 'project_control' / 'project.yaml'
        return path.relative_to(self.workbench_root).as_posix() if path.is_relative_to(self.workbench_root) else str(path)

    def yaml_path(self, row):
        path = Path(row['definition_path'])
        return path if path.is_absolute() else self.workbench_root / path

    def git_state(self, root, name='origin'):
        probe = root if root.exists() else next((p for p in root.parents if p.exists()), None)
        top = git('rev-parse', '--show-toplevel', cwd=probe) if probe else None
        top_path = Path(top).resolve() if top else None
        if top_path and top_path != root:
            return dict(kind='NESTED', top=str(top_path), branch=None, remote=None)
        if top_path == root:
            return dict(kind='EXISTING', top=str(top_path), branch=git('branch', '--show-current', cwd=root),
                        remote=git('remote', 'get-url', name, cwd=root))
        return dict(kind='INIT', top=None, branch=None, remote=None)

    def context_text(self, value):
        project = value['project']; repo = value['repository']; context = value.get('project_context', {})
        lines = ['# ' + project['name'] + ' — Project Context', '',
                 'Project ID: `' + project['id'] + '`', '',
                 'Root: `' + value['root']['path'] + '`', '',
                 'Description: ' + project.get('description', ''), '',
                 '## Architecture', '', context.get('architecture') or 'Document the project architecture here.', '',
                 '## Runtime', '', context.get('runtime') or 'Document the project runtime here.', '',
                 '## Repository', '', 'Branch: `' + repo.get('branch', '') + '`', '',
                 '## Project-specific notes', '', context.get('notes') or 'Add project-specific rules here.', '']
        return '\n'.join(lines)

    def _fingerprint(self, *parts):
        return sha(json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str).encode('utf-8'))

    def _new_value(self, fields, root, branch, name, url):
        return dict(project=dict(id=fields['id'], name=fields['name'], description=fields.get('description', ''), status='ACTIVE'),
                    root=dict(path=str(root)),
                    repository=dict(type='git', branch=branch, remote_name=name if url else '', remote_url=url),
                    actors=dict(owner=[fields['owner']], planners=[fields['planner']], implementers=[fields['implementer']], local_ai=[]),
                    agents=dict(template=self.manifest['id'], template_version=self.version, installed_version=self.version,
                                output_path='AGENTS.md', installed_sha256=sha(self.content)),
                    project_context=dict(output_path='PROJECT_CONTEXT.md', architecture=fields.get('architecture', ''),
                                         runtime=fields.get('runtime', ''), notes=fields.get('notes', '')),
                    status_policy=dict(implementation_complete='VERIFY', accepted_complete='DONE'),
                    knowledge=dict(raw_sources=[], auto_accept=False),
                    shared_knowledge=dict(enabled=False, google_drive_sync=False))

    def preview_new(self, fields):
        if not isinstance(fields, dict):
            raise ValueError('Project fields required')
        for key in ('id', 'name', 'root_path', 'branch', 'owner', 'planner', 'implementer'):
            if not isinstance(fields.get(key), str) or not fields[key].strip():
                raise ValueError('Required Project field: ' + key)
        if not ID.fullmatch(fields['id']) or any(fields[key] not in ACTORS for key in ('owner', 'planner', 'implementer')):
            raise ValueError('Invalid project ID or actor')
        root = self.root(fields['root_path'])
        branch = fields['branch'].strip()
        if git('check-ref-format', '--branch', branch, cwd=self.workbench_root) is None:
            raise ValueError('Invalid Git branch')
        name = fields.get('remote_name', 'origin') or 'origin'
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}', name):
            raise ValueError('Invalid Git remote name')
        url = remote_url(fields.get('remote_url', '') or '')
        state = self.git_state(root, name)
        if not url and state['remote']:
            url = state['remote']
        paths = [root / 'AGENTS.md', root / 'PROJECT_CONTEXT.md', root / 'project_control' / 'project.yaml']
        conflicts = []
        if self.repository.project(fields['id']):
            conflicts.append('Project ID already registered')
        if any(Path(row['root_path']).resolve() == root for row in self.repository.projects()):
            conflicts.append('Project root already registered')
        if state['kind'] == 'NESTED':
            conflicts.append('Root is inside another Git repository: ' + state['top'])
        if state['kind'] == 'EXISTING' and state['branch'] != branch:
            conflicts.append('Existing Git branch differs: ' + str(state['branch']))
        if state['remote'] and url and state['remote'] != url:
            conflicts.append('Existing Git remote URL differs')
        for path in paths:
            if path.exists() or path.is_symlink():
                conflicts.append('Bootstrap file already exists: ' + str(path))
        value = self._new_value(fields, root, branch, name, url)
        parse(yaml.safe_dump(value, allow_unicode=True), 'project')
        fingerprint = self._fingerprint(fields, str(root), state, [sha(file_bytes(p)) for p in paths], sha(self.content), self.version)
        return dict(action='CONFLICT' if conflicts else 'ADD', conflicts=conflicts, fingerprint=fingerprint,
                    project_id=fields['id'], root_path=str(root), git_action=state['kind'],
                    remote_action='ADD' if url and not state['remote'] else 'NO_CHANGE', remote_name=name if url else '', remote_url=url,
                    files=[str(p) for p in paths], agents_preview=self.content.decode('utf-8'),
                    context_preview=self.context_text(value), project_yaml=yaml.safe_dump(value, allow_unicode=True, sort_keys=False))

    def apply_new(self, fields, fingerprint):
        preview = self.preview_new(fields)
        if preview['fingerprint'] != fingerprint or preview['action'] != 'ADD':
            raise ValueError('Bootstrap preview is stale or conflicting')
        root = Path(preview['root_path'])
        value = parse(preview['project_yaml'], 'project')
        root.mkdir(parents=True, exist_ok=True)
        if preview['git_action'] == 'INIT':
            git('init', '-b', fields['branch'], cwd=root, check=True)
        if preview['remote_action'] == 'ADD':
            git('remote', 'add', preview['remote_name'], preview['remote_url'], cwd=root, check=True)
        paths = [root / 'AGENTS.md', root / 'PROJECT_CONTEXT.md', root / 'project_control' / 'project.yaml']
        payloads = [self.content, preview['context_preview'].encode('utf-8'), preview['project_yaml'].encode('utf-8')]
        paths[2].parent.mkdir(parents=True, exist_ok=True)
        created = []
        try:
            for path, data in zip(paths, payloads):
                with path.open('xb') as stream:
                    stream.write(data)
                created.append(path)
            self.repository.record_agent_install(fields['id'], self.version, sha(self.content), value, self.definition_path(root))
        except Exception:
            for path in reversed(created):
                path.unlink(missing_ok=True)
            if preview['remote_action'] == 'ADD':
                git('remote', 'remove', preview['remote_name'], cwd=root)
            raise
        return self.repository.project(fields['id'])

    def agents_status(self, project_id):
        row = self.repository.project(project_id)
        if not row:
            raise ValueError('Project not found')
        root = self.root(row['root_path'])
        path = root / 'AGENTS.md'
        actual = sha(file_bytes(path))
        installed = row['installed_version'] or 0
        return dict(project_id=project_id, root_path=str(root), canonical_version=self.version,
                    installed_version=installed, output_path=str(path), context_path=str(root / 'PROJECT_CONTEXT.md'),
                    file_exists=path.is_file(), context_exists=(root / 'PROJECT_CONTEXT.md').is_file(),
                    local_modified=bool(actual and row['agents_installed_hash'] and actual != row['agents_installed_hash']),
                    update_available=installed < self.version or not path.is_file())

    def preview_agents(self, project_id):
        row = self.repository.project(project_id)
        if not row:
            raise ValueError('Project not found')
        root = self.root(row['root_path']); agents = root / 'AGENTS.md'; context = root / 'PROJECT_CONTEXT.md'
        definition = self.yaml_path(row)
        imported = self.workbench_root / 'project_control' / 'imports' / project_id
        if not definition.is_file() or not (definition.resolve().is_relative_to(root) or definition.resolve().is_relative_to(imported)):
            raise ValueError('Project YAML must be under its project root or Workbench imports')
        if agents.is_symlink() or context.is_symlink():
            raise ValueError('Agent files must be real files, not symlinks')
        current = file_bytes(agents); context_current = file_bytes(context)
        installed = row['installed_version'] or 0
        action = 'INSTALL' if current is None else 'UPDATE' if installed < self.version or current != self.content else 'NO_CHANGE'
        yaml_bytes = definition.read_bytes()
        yaml_value = parse(yaml_bytes.decode('utf-8-sig'), 'project')
        fingerprint = self._fingerprint(project_id, sha(current), sha(context_current), sha(yaml_bytes),
                                        row['definition_hash'], installed, sha(self.content), self.version)
        return dict(action=action, project_id=project_id, fingerprint=fingerprint, output_path=str(agents),
                    context_path=str(context), current_version=installed, template_version=self.version,
                    local_modified=bool(current and row['agents_installed_hash'] and sha(current) != row['agents_installed_hash']),
                    will_backup=bool(current and current != self.content),
                    current_text=current.decode('utf-8', errors='replace') if current else '',
                    template_text=self.content.decode('utf-8'),
                    context_action='KEEP' if context_current is not None else 'CREATE',
                    context_preview=self.context_text(yaml_value))

    def apply_agents(self, project_id, fingerprint, approved):
        if approved is not True:
            raise ValueError('Explicit template approval required')
        preview = self.preview_agents(project_id)
        if preview['fingerprint'] != fingerprint:
            raise ValueError('Template preview is stale')
        if preview['action'] == 'NO_CHANGE' and preview['context_action'] == 'KEEP':
            return self.agents_status(project_id)
        row = self.repository.project(project_id); root = self.root(row['root_path'])
        agents = root / 'AGENTS.md'; context = root / 'PROJECT_CONTEXT.md'; definition_path = self.yaml_path(row)
        old_agent = file_bytes(agents); old_yaml = definition_path.read_bytes(); created_context = False
        old_value = parse(old_yaml.decode('utf-8-sig'), 'project')
        new_value = json.loads(json.dumps(old_value))
        new_value['agents'] = dict(template=self.manifest['id'], template_version=self.version,
                                   installed_version=self.version, output_path='AGENTS.md', installed_sha256=sha(self.content))
        new_value.setdefault('project_context', {})['output_path'] = 'PROJECT_CONTEXT.md'
        new_yaml = yaml.safe_dump(new_value, allow_unicode=True, sort_keys=False).encode('utf-8')
        backup = None
        if old_agent is not None and old_agent != self.content:
            suffix = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
            backup = root / ('AGENTS.md.before-template-v' + str(self.version) + '-' + suffix + '.bak')
            with backup.open('xb') as stream:
                stream.write(old_agent)
        try:
            if old_agent != self.content:
                self._replace(agents, self.content)
            if not context.exists():
                with context.open('x', encoding='utf-8') as stream:
                    stream.write(preview['context_preview'])
                created_context = True
            self._replace(definition_path, new_yaml)
            self.repository.record_agent_install(project_id, self.version, sha(self.content), new_value, row['definition_path'])
        except Exception:
            if old_agent is None:
                agents.unlink(missing_ok=True)
            else:
                self._replace(agents, old_agent)
            if created_context:
                context.unlink(missing_ok=True)
            self._replace(definition_path, old_yaml)
            raise
        return dict(self.agents_status(project_id), backup_path=str(backup) if backup else None)

    @staticmethod
    def _replace(path, data):
        temporary = path.with_name(path.name + '.bootstrap.tmp')
        temporary.write_bytes(data)
        os.replace(temporary, path)

    def preview_remote(self, project_id, name, url):
        row = self.repository.project(project_id)
        if not row:
            raise ValueError('Project not found')
        if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}', name):
            raise ValueError('Invalid remote name')
        url = remote_url(url)
        if not url:
            raise ValueError('Remote URL required')
        root = self.root(row['root_path']); state = self.git_state(root, name)
        if state['kind'] != 'EXISTING':
            raise ValueError('Project root is not its own Git repository')
        action = 'NO_CHANGE' if state['remote'] == url else 'ADD' if not state['remote'] else 'UPDATE'
        definition = self.yaml_path(row)
        fingerprint = self._fingerprint(project_id, name, url, state, sha(file_bytes(definition)), row['definition_hash'])
        return dict(project_id=project_id, remote_name=name, yaml_url=row['remote_url'], current_url=state['remote'],
                    proposed_url=url, action=action, fingerprint=fingerprint, git_network_calls=0, push=False)

    def apply_remote(self, project_id, name, url, fingerprint, approved):
        if approved is not True:
            raise ValueError('Explicit remote approval required')
        preview = self.preview_remote(project_id, name, url)
        if preview['fingerprint'] != fingerprint:
            raise ValueError('Remote preview is stale')
        row = self.repository.project(project_id); root = self.root(row['root_path'])
        definition = self.yaml_path(row)
        old_yaml = definition.read_bytes(); value = parse(old_yaml.decode('utf-8-sig'), 'project')
        value.setdefault('repository', {})['remote_name'] = name
        value['repository']['remote_url'] = url
        if preview['action'] == 'ADD':
            git('remote', 'add', name, url, cwd=root, check=True)
        elif preview['action'] == 'UPDATE':
            git('remote', 'set-url', name, url, cwd=root, check=True)
        try:
            self._replace(definition, yaml.safe_dump(value, allow_unicode=True, sort_keys=False).encode('utf-8'))
            self.repository.put_project(value, row['definition_path'])
        except Exception:
            self._replace(definition, old_yaml)
            if preview['action'] == 'ADD':
                git('remote', 'remove', name, cwd=root)
            elif preview['action'] == 'UPDATE':
                git('remote', 'set-url', name, preview['current_url'], cwd=root)
            raise
        return self.preview_remote(project_id, name, url)
