"""prompt_library-owned SQL. Sessions retain atomic multi-statement feature operations."""
from contextlib import contextmanager
import json
class PromptRepository:
    def __init__(self, database):self.database=database
    @contextmanager
    def session(self):
        with self.database.connect() as con:yield Session(con)
class Session:
    def __init__(self, con):self._con=con
    def get_prompt(self, params=()):
        return self._con.execute('SELECT * FROM prompts WHERE id=?', params)

    def begin_write(self, params=()):
        return self._con.execute('BEGIN IMMEDIATE', params)

    def list_prompts(self, limit=-1, offset=0, prompt_type=None):
        return self._con.execute('SELECT * FROM prompts WHERE (? IS NULL OR type=?) ORDER BY favorite DESC,updated_at DESC LIMIT ? OFFSET ?', (prompt_type,prompt_type,limit,offset))

    def versions_ascending(self, params=()):
        return self._con.execute('SELECT record FROM prompt_versions WHERE id=? ORDER BY version', params)

    def versions_descending(self, params=()):
        return self._con.execute('SELECT record FROM prompt_versions WHERE id=? ORDER BY version DESC', params)

    def write_record(self, record):
        r=dict(record)
        for k in ('tags','text_encoders','metadata','assets'):r[k]=json.dumps(r[k],ensure_ascii=False)
        columns=tuple(r)
        allowed={'id','title','type','model','text_encoders','prompt','negative_prompt','memo','tags','favorite','reference','created_at','updated_at','version','model_type','analysis','metadata','assets'}
        if set(columns)!=allowed:raise ValueError('Invalid prompt fields')
        # UPSERT preserves row identity and does not invoke REPLACE delete semantics.
        self._con.execute('INSERT INTO prompts ('+','.join(columns)+') VALUES ('+','.join('?' for _ in columns)+') ON CONFLICT(id) DO UPDATE SET '+','.join(k+'=excluded.'+k for k in columns if k!='id'),tuple(r.values()))
        self._con.execute('INSERT INTO prompt_versions VALUES(?,?,?)',(r['id'],r['version'],json.dumps(record,ensure_ascii=False)))
