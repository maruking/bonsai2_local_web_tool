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

    def search(self,b):
        where=[];args=[]
        text="title||' '||prompt||' '||negative_prompt||' '||tags||' '||model||' '||model_type||' '||text_encoders||' '||memo||' '||analysis"
        if b.get('query'):where.append('instr(lower('+text+'),lower(?))>0');args.append(str(b['query'])[:2000])
        for key in ('type','model'):
            if b.get(key):where.append(key+'=?');args.append(b[key])
        for key,column in [('tag','tags'),('text_encoder','text_encoders')]:
            if b.get(key):where.append('EXISTS(SELECT 1 FROM json_each('+column+') WHERE value=?)');args.append(b[key])
        limit=min(200,max(1,int(b.get('limit',50))));offset=max(0,int(b.get('offset',0)))
        rows=self._con.execute('SELECT * FROM prompts'+(' WHERE '+' AND '.join(where) if where else '')+' ORDER BY favorite DESC,updated_at DESC,id LIMIT ? OFFSET ?',(*args,limit+1,offset)).fetchall()
        suggestions={'models':[r[0] for r in self._con.execute("SELECT DISTINCT model FROM prompts WHERE model!='' ORDER BY model LIMIT 200")]}
        for key,column in [('tags','tags'),('text_encoders','text_encoders')]:suggestions[key]=[r[0] for r in self._con.execute('SELECT DISTINCT value FROM prompts,json_each('+column+') ORDER BY value LIMIT 200')]
        return rows[:limit],suggestions,offset+limit if len(rows)>limit else None

    def duplicate_ids(self,prompt,source_hash):
        return [r[0] for r in self._con.execute("SELECT id FROM prompts WHERE prompt=? AND json_extract(metadata,'$.source_sha256')=? ORDER BY id",(prompt,source_hash))]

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
