import json,time,uuid
from backend.services.search import result,page

class Repository:
    def __init__(self,database):self.database=database
    def get(self,ident):
        with self.database.connect() as con:r=con.execute('SELECT * FROM color_analyses WHERE id=?',(ident,)).fetchone()
        if not r:raise ValueError('Color analysis not found')
        return dict(json.loads(r['document_json']),id=r['id'],created=r['created'],updated=r['updated'],version=r['version'])
    def create(self,d):
        ident=uuid.uuid4().hex;now=time.time()
        with self.database.transaction() as con:con.execute('INSERT INTO color_analyses VALUES(?,?,?,?,?,?)',(ident,d['source_asset_id'],now,now,1,json.dumps(d,ensure_ascii=False)))
        return self.get(ident)
    def update(self,ident,version,changes):
        with self.database.transaction() as con:
            r=con.execute('SELECT * FROM color_analyses WHERE id=?',(ident,)).fetchone()
            if not r or r['version']!=version:raise ValueError('Analysis changed; reopen before saving')
            d=json.loads(r['document_json']);d.update(changes)
            con.execute('UPDATE color_analyses SET document_json=?,version=version+1,updated=? WHERE id=?',(json.dumps(d,ensure_ascii=False),time.time(),ident))
        return self.get(ident)
    def search(self,q):
        sql='';args=[]
        for term in q.text.split():sql+=' AND instr(lower(document_json),lower(?))>0';args.append(term)
        with self.database.connect() as con:rows=con.execute('SELECT * FROM color_analyses WHERE 1=1'+sql+' ORDER BY created DESC LIMIT ? OFFSET ?',(*args,q.limit+1,q.offset)).fetchall()
        return page([result('color_recolor','color_recolor',r['id'],d['filename'],d['notes'],'palette',metadata=dict(source_asset_id=d['source_asset_id'],scope=d['scope'],created=r['created'],character=(d['context']['character'] or {}).get('name'),primary=next((p['hex'] for p in d['palette'] if p['role']=='PRIMARY'),None),targets=[m['target']['hex'] for m in (d.get('recipe') or {}).get('mappings',[]) if m['action']=='change'],status=(d.get('recipe') or {}).get('status','NO_RECIPE'))) for r in rows for d in [json.loads(r['document_json'])]],q)
