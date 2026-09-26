import json,time,uuid
from backend.services.search import result,page

class Repository:
    def __init__(self,database):self.database=database
    def get(self,ident):
        with self.database.connect() as con:r=con.execute('SELECT * FROM background_remove_runs WHERE id=?',(ident,)).fetchone()
        if not r:raise ValueError('Background run not found')
        return dict(json.loads(r['document_json']),id=r['id'],created=r['created'],updated=r['updated'],version=r['version'])
    def create(self,d):
        ident=uuid.uuid4().hex;now=time.time()
        with self.database.transaction() as con:con.execute('INSERT INTO background_remove_runs VALUES(?,?,?,?,?,?)',(ident,d['source_asset_id'],now,now,1,json.dumps(d,ensure_ascii=False)))
        return self.get(ident)
    def update(self,ident,version,changes):
        with self.database.transaction() as con:
            r=con.execute('SELECT * FROM background_remove_runs WHERE id=?',(ident,)).fetchone()
            if not r or r['version']!=version:raise ValueError('Run changed; reopen before saving')
            d=json.loads(r['document_json']);d.update(changes)
            con.execute('UPDATE background_remove_runs SET document_json=?,version=version+1,updated=? WHERE id=?',(json.dumps(d,ensure_ascii=False),time.time(),ident))
        return self.get(ident)
    def append(self,ident,entry):
        with self.database.transaction() as con:
            r=con.execute('SELECT document_json FROM background_remove_runs WHERE id=?',(ident,)).fetchone()
            if not r:raise ValueError('Run not found')
            d=json.loads(r[0]);d['results'].append(entry)
            con.execute('UPDATE background_remove_runs SET document_json=?,version=version+1,updated=? WHERE id=?',(json.dumps(d,ensure_ascii=False),time.time(),ident))
        return self.get(ident)
    def search(self,q):
        sql='';args=[]
        for word in q.text.split():sql+=' AND instr(lower(document_json),lower(?))>0';args.append(word)
        with self.database.connect() as con:rows=con.execute('SELECT * FROM background_remove_runs WHERE 1=1'+sql+' ORDER BY created DESC LIMIT ? OFFSET ?',(*args,q.limit+1,q.offset)).fetchall()
        return page([result('advanced_background_remove','advanced_background_remove',r['id'],d['filename'],d.get('notes',''),'background_remove',metadata=dict(created=r['created'],source_asset_id=d['source_asset_id'],character=(d['context']['character'] or {}).get('name'),backends=[e['backend_kind'] for e in d['results']],quality=[e['review_status'] for e in d['results']],preferred=next((e['backend_kind'] for e in d['results'] if e['preferred']),None))) for r in rows for d in [json.loads(r['document_json'])]],q)
