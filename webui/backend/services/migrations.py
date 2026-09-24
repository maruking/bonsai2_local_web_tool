"""Explicit, transactional sqlite3 migrations discovered from owner directories."""
from pathlib import Path
from contextlib import closing
import datetime, hashlib, json, re, sqlite3
from backend.services.database import DatabaseFactory
APP_VERSION='architecture-stage-6'
LEDGER="CREATE TABLE IF NOT EXISTS schema_migrations(owner TEXT NOT NULL,revision TEXT NOT NULL,checksum TEXT NOT NULL,applied_at TEXT NOT NULL,app_version TEXT NOT NULL,PRIMARY KEY(owner,revision))"
def statements(text):
    pending=''
    for line in text.splitlines(True):
        pending+=line
        if sqlite3.complete_statement(pending):
            yield pending.strip();pending=''
    if pending.strip():raise ValueError('Incomplete migration SQL')
def discover(project, owners=None, shared=False, database=None):
    found=[]
    for path in sorted((Path(project)/'features').glob('*/migrations/*.sql')):
        owner=path.parent.parent.name
        config=path.parent/'owner.json'
        scope=json.loads(config.read_text(encoding='utf-8')).get('database','shared') if config.exists() else 'shared'
        if (owners is None or owner in owners) and (database is None or database in (scope if isinstance(scope,list) else [scope])):found.append((owner,path.stem,path))
    if shared:
        for path in sorted((Path(project)/'webui/backend/migrations').glob('*/*.sql')):
            if owners is None or path.parent.name in owners:found.append((path.parent.name,path.stem,path))
    return found
def _prepared(con, sql):
    # Existing objects must match the inspected baseline; unknown layouts stop.
    match=re.search(r'CREATE TABLE(?: IF NOT EXISTS)? (\w+)',sql,re.I)
    if match and con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(match[1],)).fetchone():
        name=match[1]
        with closing(sqlite3.connect(':memory:')) as expected:
            expected.execute(sql)
            actual={r[1]:(r[2].upper(),r[5]) for r in con.execute('PRAGMA table_info('+name+')')}
            wanted={r[1]:(r[2].upper(),r[5]) for r in expected.execute('PRAGMA table_info('+name+')')}
            if any(actual.get(k)!=v for k,v in wanted.items()):raise ValueError('Unknown baseline schema: '+name)
            fk=[tuple(r)[2:8] for r in expected.execute('PRAGMA foreign_key_list('+name+')')]
            found=[tuple(r)[2:8] for r in con.execute('PRAGMA foreign_key_list('+name+')')]
            if sorted(fk)!=sorted(found):raise ValueError('Unknown foreign key baseline: '+name)
        return None
    match=re.search(r'ALTER TABLE (\w+) ADD COLUMN (\w+) (\w+)',sql,re.I)
    if match:
        columns={r[1]:r[2].upper() for r in con.execute('PRAGMA table_info('+match[1]+')')}
        if match[2] in columns:
            if columns[match[2]]!=match[3].upper():raise ValueError('Unknown column baseline')
            return None
    return sql
class MigrationRunner:
    def __init__(self, database, migrations):self.database=database;self.migrations=migrations
    def plan(self):
        state={(x['owner'],x['revision']):x for x in self.database.migration_state()}
        plan=[]
        with self.database.connect() as source, closing(sqlite3.connect(':memory:')) as probe:
            source.backup(probe)
            if probe.execute('PRAGMA foreign_key_check').fetchall():raise ValueError('Foreign key violations: STOP; no repair performed')
            for owner,revision,path in self.migrations:
                sql=path.read_text(encoding='utf-8');checksum=hashlib.sha256(sql.encode()).hexdigest()
                old=state.get((owner,revision))
                if old:
                    if old['checksum']!=checksum:raise ValueError('Applied migration checksum changed: '+str(path))
                    continue
                operations=[];baseline=[]
                for stmt in statements(sql):
                    prepared=_prepared(probe,stmt)
                    if prepared:probe.execute(prepared);operations.append(prepared)
                    else:baseline.append(stmt)
                plan.append(dict(owner=owner,revision=revision,checksum=checksum,operations=operations,baseline=baseline))
        return plan
    def apply(self, report, backup):
        plan=self.plan()
        Path(report).parent.mkdir(parents=True,exist_ok=True)
        Path(report).write_text(json.dumps({'database':str(self.database.path),'inspection':self.database.inspect(),'plan':plan},indent=2),encoding='utf-8')
        if not plan:return []
        self.database.backup(backup)
        with self.database.transaction() as con:
            con.execute(LEDGER)
            for item in plan:
                for stmt in item['operations']:con.execute(stmt)
                con.execute('INSERT INTO schema_migrations VALUES(?,?,?,?,?)',(item['owner'],item['revision'],item['checksum'],datetime.datetime.now(datetime.timezone.utc).isoformat(),APP_VERSION))
            if con.execute('PRAGMA foreign_key_check').fetchall():raise ValueError('Migration introduced FK violations')
            if con.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('Migration integrity failure')
        return plan
    def require_current(self):
        if self.plan():raise RuntimeError('Database migration required. Run scripts/migrate_data.py --apply after reviewing its --plan output.')
