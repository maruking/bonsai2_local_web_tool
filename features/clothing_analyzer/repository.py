import json
import time
import uuid
from backend.services.search import result,page

class Repository:
    def __init__(self,database): self.database=database
    @staticmethod
    def decode(r): return dict(json.loads(r['document_json']),id=r['id'],source_asset_id=r['source_asset_id'],created=r['created'],updated=r['updated'],version=r['version'])
    def get(self,ident):
        with self.database.connect() as con: r=con.execute('SELECT * FROM clothing_analyses WHERE id=?',(ident,)).fetchone()
        if not r: raise ValueError('Clothing Analysis not found')
        return self.decode(r)
    def create(self,data):
        ident=uuid.uuid4().hex;now=time.time()
        with self.database.transaction() as con: con.execute('INSERT INTO clothing_analyses VALUES(?,?,?,?,?,?)',(ident,data['source_asset_id'],now,now,1,json.dumps(data,ensure_ascii=False)))
        return self.get(ident)
    def update(self,ident,version,changes):
        with self.database.transaction() as con:
            r=con.execute('SELECT * FROM clothing_analyses WHERE id=?',(ident,)).fetchone()
            if not r or r['version']!=version: raise ValueError('Analysis changed; reopen before saving')
            d=json.loads(r['document_json']);d.update(changes)
            con.execute('UPDATE clothing_analyses SET document_json=?,updated=?,version=version+1 WHERE id=?',(json.dumps(d,ensure_ascii=False),time.time(),ident))
        return self.get(ident)
    def search(self,q):
        where='';args=[]
        for word in q.text.split(): where+=' AND instr(lower(document_json),lower(?))>0';args.append(word)
        with self.database.connect() as con: rows=con.execute('SELECT * FROM clothing_analyses WHERE 1=1'+where+' ORDER BY created DESC LIMIT ? OFFSET ?',(*args,q.limit+1,q.offset)).fetchall()
        return page([result('clothing_analyzer','clothing_analyzer',r['id'],d['filename'],d['notes'],'clothing_analysis',metadata=dict(source_asset_id=r['source_asset_id'],created=r['created'],character=(d.get('character') or {}).get('name'),state=(d.get('state') or {}).get('name'),count=len(d['items']),status=d['ai_status'])) for r in rows for d in [json.loads(r['document_json'])]],q)
