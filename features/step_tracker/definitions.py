"""Small, bounded YAML definitions. Runtime fields are deliberately excluded from revisions."""
import hashlib
import json
import re

import yaml

STATUSES = {'TODO', 'DOING', 'VERIFY', 'DONE', 'HOLD'}
ACTORS = {'MARU', 'CHAPPY_LOCAL', 'CHAPPY_WEB', 'CODEX', 'COPILOT', 'BONSAI', 'SYSTEM'}
ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}\Z')


class UniqueLoader(yaml.SafeLoader):
    pass


def unique_mapping(loader, node):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        if not isinstance(key, str) or key in result:
            raise ValueError('YAML keys must be unique strings')
        result[key] = loader.construct_object(value_node)
    return result


UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping)


def parse(text, kind):
    if not isinstance(text, str) or len(text.encode('utf-8')) > 256_000:
        raise ValueError('YAML must be text of at most 256 KB')
    try:
        value = yaml.load(text, Loader=UniqueLoader)
    except yaml.YAMLError as exc:
        raise ValueError('Invalid YAML: ' + str(exc)) from exc
    if not isinstance(value, dict):
        raise ValueError('YAML root must be a mapping')
    validate(value, kind)
    try:
        json.dumps(value)
    except (TypeError, ValueError) as exc:
        raise ValueError('YAML contains unsupported scalar values') from exc
    return value


def required(mapping, field):
    value = mapping.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(field + ' is required')
    return value.strip()


def mapping(value, field):
    if not isinstance(value, dict):
        raise ValueError(field + ' must be a mapping')
    return value


def validate(value, kind):
    if kind == 'project':
        project = mapping(value.get('project'), 'project')
        ident = required(project, 'id')
        if not ID.fullmatch(ident):
            raise ValueError('Invalid project.id')
        required(project, 'name')
        required(mapping(value.get('root'), 'root'), 'path')
        status = project.get('status', 'ACTIVE')
        if not isinstance(status, str) or status not in ('ACTIVE', 'HOLD', 'ARCHIVED'):
            raise ValueError('Invalid project status')
        if not isinstance(project.get('description', ''), str):
            raise ValueError('project.description must be text')
        repo = mapping(value.get('repository', {}), 'repository')
        if repo.get('type', 'git') != 'git':
            raise ValueError('Only git repositories are supported in C-1')
        if not isinstance(repo.get('branch', ''), str):
            raise ValueError('repository.branch must be text')
        if not isinstance(repo.get('remote_name', ''), str) or not isinstance(repo.get('remote_url', ''), str):
            raise ValueError('repository remote fields must be text')
        agents = mapping(value.get('agents', {}), 'agents')
        if agents:
            if agents.get('template') != 'common-ai-development' or agents.get('output_path') != 'AGENTS.md':
                raise ValueError('agents must use the common template and root AGENTS.md')
            for field in ('template_version', 'installed_version'):
                if type(agents.get(field)) is not int or agents[field] < 0:
                    raise ValueError('Invalid agents.' + field)
            if agents['template_version'] < 1 or agents['installed_version'] > agents['template_version']:
                raise ValueError('Invalid agents template version order')
            if agents.get('installed_sha256') is not None and not isinstance(agents['installed_sha256'], str):
                raise ValueError('Invalid agents.installed_sha256')
        context = mapping(value.get('project_context', {}), 'project_context')
        if context and context.get('output_path') != 'PROJECT_CONTEXT.md':
            raise ValueError('Project context must be at root PROJECT_CONTEXT.md')
        actors = mapping(value.get('actors', {}), 'actors')
        for role, names in actors.items():
            if not isinstance(names, list) or any(not isinstance(name, str) or name not in ACTORS for name in names):
                raise ValueError('Invalid actors.' + role)
        policy = mapping(value.get('status_policy', {}), 'status_policy')
        if policy.get('implementation_complete', 'VERIFY') != 'VERIFY' or policy.get('accepted_complete', 'DONE') != 'DONE':
            raise ValueError('Unsupported status policy')
    elif kind == 'step':
        step = mapping(value.get('step'), 'step')
        for field in ('id', 'project_id'):
            ident = required(step, field)
            if not ID.fullmatch(ident):
                raise ValueError('Invalid step.' + field)
        required(step, 'title')
        required(value, 'objective')
        status = step.get('status', 'TODO')
        if not isinstance(status, str) or status not in STATUSES:
            raise ValueError('Invalid step status')
        actors = mapping(value.get('actors', {}), 'actors')
        for role, names in actors.items():
            if not isinstance(names, list) or any(not isinstance(name, str) or name not in ACTORS for name in names):
                raise ValueError('Invalid actors.' + role)
        git = mapping(value.get('git', {}), 'git')
        if not isinstance(git.get('branch', ''), str) or any(
                git.get(key) is not None and not isinstance(git[key], str)
                for key in ('start_commit', 'result_commit')):
            raise ValueError('git branch and commits must be text')
    else:
        raise ValueError('Unknown definition kind')


def editable(value, kind):
    """Declarative columns only; status, actual result and commits remain SQLite-owned."""
    data = json.loads(json.dumps(value))
    if kind == 'project':
        data['project'].pop('status', None)
        if isinstance(data.get('agents'), dict):
            data['agents'].pop('installed_version', None)
            data['agents'].pop('installed_sha256', None)
    else:
        data['step'].pop('status', None)
        data.pop('result', None)
        git = data.get('git', {})
        for field in ('start_commit', 'result_commit'):
            git.pop(field, None)
    return data


def digest(value, kind):
    canonical = json.dumps(editable(value, kind), ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def differences(old, new, kind):
    before, after = editable(old, kind), editable(new, kind)
    keys = sorted(before.keys() | after.keys())
    return [{'field': key, 'current': before.get(key), 'yaml': after.get(key), 'applied': after.get(key)}
            for key in keys if before.get(key) != after.get(key)]
