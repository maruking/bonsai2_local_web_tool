import json,time,uuid
from backend.services.search import result,page

class Repository:
    def __init__(self,database):self.database=database
    def get(self,ident):
        with self.database.connect() as con:r=con.execute('SELECT * FROM composition_runs WHERE id=?',(ident,)).fetchone()
        if not r:raise ValueError('Composition run not found')
        return dict(json.loads(r['document_json']),id=r['id'],created=r['created'],updated=r['updated'],version=r['version'])
    def create(self,d):
        ident=uuid.uuid4().hex;now=time.time()
        with self.database.transaction() as con:con.execute('INSERT INTO composition_runs VALUES(?,?,?,?,?,?)',(ident,d['source_asset_id'],now,now,1,json.dumps(d,ensure_ascii=False)))
        return self.get(ident)
    def update(self,ident,version,changes):
        with self.database.transaction() as con:
            r=con.execute('SELECT * FROM composition_runs WHERE id=?',(ident,)).fetchone()
            if not r or r['version']!=version:raise ValueError('Run changed; reopen before saving')
            d=json.loads(r['document_json']);d.update(changes)
            con.execute('UPDATE composition_runs SET document_json=?,version=version+1,updated=? WHERE id=?',(json.dumps(d,ensure_ascii=False),time.time(),ident))
        return self.get(ident)
    def finish_review(self,ident,review):
        # Merge only review data in one transaction; concurrent plan edits are preserved.
        with self.database.transaction() as con:
            r=con.execute('SELECT document_json FROM composition_runs WHERE id=?',(ident,)).fetchone();d=json.loads(r[0]);d['review']=review
            con.execute('UPDATE composition_runs SET document_json=?,version=version+1,updated=? WHERE id=?',(json.dumps(d,ensure_ascii=False),time.time(),ident))
    def search(self,q):
        sql='';args=[]
        for term in q.text.split():sql+=' AND instr(lower(document_json),lower(?))>0';args.append(term)
        with self.database.connect() as con:rows=con.execute('SELECT * FROM composition_runs WHERE 1=1'+sql+' ORDER BY created DESC LIMIT ? OFFSET ?',(*args,q.limit+1,q.offset)).fetchall()
        return page([result('composition_crop','composition_crop',r['id'],d['filename'],d['notes'],'crop_plan',metadata=dict(source_asset_id=d['source_asset_id'],intent=d['intent'],ratio=d['target_ratio'],created=r['created'],character=(d['context']['character'] or {}).get('name'),selected=(d['plan'] or {}).get('kind'),user_adjusted=(d['plan'] or {}).get('source')=='USER_DEFINED',saved=bool(d['plan']))) for r in rows for d in [json.loads(r['document_json'])]],q)
