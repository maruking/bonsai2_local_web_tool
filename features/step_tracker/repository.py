"""C-1 SQLite runtime state; updates to definitions never overwrite execution state."""
import json
import re
from datetime import datetime, timezone

from .definitions import digest, editable


def now():
    return datetime.now(timezone.utc).isoformat()


def decode(row):
    if row is None:
        return None
    data = dict(row)
    for key in ('definition_json', 'result_json'):
        if data.get(key):
            data[key[:-5]] = json.loads(data.pop(key))
        else:
            data.pop(key, None)
            if key == 'result_json':
                data['result'] = None
    return data


class Repository:
    def __init__(self, database):
        self.database = database

    def projects(self):
        with self.database.connect() as con:
            return [decode(row) for row in con.execute('SELECT * FROM development_projects ORDER BY name,project_id')]

    def project(self, ident):
        with self.database.connect() as con:
            return decode(con.execute('SELECT * FROM development_projects WHERE project_id=?', (ident,)).fetchone())

    def steps(self, project_id, status=None):
        with self.database.connect() as con:
            return [decode(row) for row in con.execute(
                'SELECT * FROM development_steps WHERE project_id=? AND (? IS NULL OR status=?) ORDER BY created_at,step_id',
                (project_id, status, status))]

    def step(self, project_id, step_id):
        with self.database.connect() as con:
            return decode(con.execute('SELECT * FROM development_steps WHERE project_id=? AND step_id=?',
                                      (project_id, step_id)).fetchone())

    def put_project(self, value, path, *, install=None):
        project = value['project']; ident = project['id']; stamp = now()
        remote = value.get('repository', {})
        agents = value.get('agents', {})
        context = value.get('project_context', {})
        with self.database.transaction() as con:
            row = con.execute('SELECT * FROM development_projects WHERE project_id=?', (ident,)).fetchone()
            payload = json.dumps(value, ensure_ascii=False)
            revision = digest(value, 'project')
            if row:
                con.execute('UPDATE development_projects SET name=?,description=?,root_path=?,repository_type=?,repository_branch=?,definition_path=?,definition_hash=?,definition_json=?,remote_name=?,remote_url=?,agents_template=?,template_version=?,agents_output_path=?,context_path=?,updated_at=? WHERE project_id=?',
                            (project['name'], project.get('description', ''), value['root']['path'], value.get('repository', {}).get('type', 'git'),
                             remote.get('branch', ''), path, revision, payload, remote.get('remote_name', ''), remote.get('remote_url', ''),
                             agents.get('template', ''), agents.get('template_version'), agents.get('output_path', 'AGENTS.md'),
                             context.get('output_path', 'PROJECT_CONTEXT.md'), stamp, ident))
            else:
                con.execute('INSERT INTO development_projects(project_id,name,description,root_path,repository_type,repository_branch,status,definition_path,definition_hash,definition_json,created_at,updated_at,remote_name,remote_url,agents_template,template_version,installed_version,agents_output_path,agents_installed_hash,context_path) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                            (ident, project['name'], project.get('description', ''), value['root']['path'], value.get('repository', {}).get('type', 'git'),
                             remote.get('branch', ''), project.get('status', 'ACTIVE'), path, revision, payload, stamp, stamp,
                             remote.get('remote_name', ''), remote.get('remote_url', ''), agents.get('template', ''), agents.get('template_version'),
                             0, agents.get('output_path', 'AGENTS.md'), None, context.get('output_path', 'PROJECT_CONTEXT.md')))
            if install is not None:
                version, content_hash = install
                con.execute('UPDATE development_projects SET installed_version=?,agents_installed_hash=? WHERE project_id=?',
                            (version, content_hash, ident))
        return self.project(ident)

    def record_agent_install(self, project_id, version, content_hash, definition, path):
        """Actual installation metadata is runtime-owned; YAML cannot roll it back."""
        if definition['project']['id'] != project_id:
            raise ValueError('Project ID mismatch')
        return self.put_project(definition, path, install=(version, content_hash))

    def put_step(self, value, path):
        step = value['step']; project_id, step_id = step['project_id'], step['id']; stamp = now()
        with self.database.transaction() as con:
            if not con.execute('SELECT 1 FROM development_projects WHERE project_id=?', (project_id,)).fetchone():
                raise ValueError('Project is not registered: ' + project_id)
            row = con.execute('SELECT * FROM development_steps WHERE project_id=? AND step_id=?', (project_id, step_id)).fetchone()
            payload = json.dumps(value, ensure_ascii=False); revision = digest(value, 'step')
            next_step = value.get('next_step')
            if not isinstance(next_step, str):
                next_step = json.dumps(next_step, ensure_ascii=False) if next_step is not None else None
            if row:
                con.execute('UPDATE development_steps SET title=?,objective=?,definition_path=?,definition_version=?,definition_hash=?,definition_json=?,next_step=?,updated_at=? WHERE project_id=? AND step_id=?',
                            (step['title'], value['objective'], path, row['definition_version'] + (revision != row['definition_hash']), revision, payload,
                             next_step, stamp, project_id, step_id))
            else:
                status = step.get('status', 'TODO')
                if status in ('VERIFY', 'DONE'):
                    raise ValueError('Imported steps cannot begin as VERIFY or DONE')
                git = value.get('git', {})
                con.execute('INSERT INTO development_steps VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                            (project_id, step_id, step['title'], status, value['objective'], path, 1, revision, payload,
                             git.get('branch', ''), git.get('start_commit'), None, None, next_step, stamp,
                             stamp if status == 'DOING' else None, stamp if status == 'VERIFY' else None,
                             stamp if status == 'DONE' else None, stamp))
        return self.step(project_id, step_id)

    def status(self, project_id, step_id, target, *, result=None, result_commit=None):
        stamp = now()
        with self.database.transaction() as con:
            row = con.execute('SELECT * FROM development_steps WHERE project_id=? AND step_id=?', (project_id, step_id)).fetchone()
            if not row:
                raise ValueError('Step not found')
            source = row['status']
            if (source, target) not in {('TODO', 'DOING'), ('DOING', 'VERIFY'), ('TODO', 'HOLD'), ('DOING', 'HOLD'), ('HOLD', 'TODO'), ('HOLD', 'DOING')}:
                raise ValueError('Status transition is not permitted; DONE requires owner acceptance and next-step transition')
            if target == 'VERIFY' and (not result or not result_commit):
                raise ValueError('VERIFY requires Step Result and actual result commit')
            if target == 'VERIFY' and (not isinstance(result, dict) or not re.fullmatch(r'[0-9a-fA-F]{40}', result_commit)):
                raise ValueError('VERIFY requires a JSON object and 40-character Git commit')
            con.execute('UPDATE development_steps SET status=?,result_json=COALESCE(?,result_json),result_commit=COALESCE(?,result_commit),started_at=CASE WHEN ?="DOING" THEN COALESCE(started_at,?) ELSE started_at END,verified_at=CASE WHEN ?="VERIFY" THEN ? ELSE verified_at END,updated_at=? WHERE project_id=? AND step_id=?',
                        (target, json.dumps(result, ensure_ascii=False) if result is not None else None, result_commit,
                         target, stamp, target, stamp, stamp, project_id, step_id))
        return self.step(project_id, step_id)

    def accept_and_start(self, project_id, previous_id, current_id):
        if previous_id == current_id:
            raise ValueError('Previous and current steps must differ')
        stamp = now()
        with self.database.transaction() as con:
            previous = con.execute('SELECT status FROM development_steps WHERE project_id=? AND step_id=?', (project_id, previous_id)).fetchone()
            current = con.execute('SELECT status FROM development_steps WHERE project_id=? AND step_id=?', (project_id, current_id)).fetchone()
            if not previous or previous['status'] != 'VERIFY' or not current or current['status'] != 'TODO':
                raise ValueError('Expected previous VERIFY and next TODO in the same project')
            con.execute('UPDATE development_steps SET status="DONE",completed_at=?,updated_at=? WHERE project_id=? AND step_id=?',
                        (stamp, stamp, project_id, previous_id))
            con.execute('UPDATE development_steps SET status="DOING",started_at=?,updated_at=? WHERE project_id=? AND step_id=?',
                        (stamp, stamp, project_id, current_id))
        return {'previous': self.step(project_id, previous_id), 'current': self.step(project_id, current_id)}
