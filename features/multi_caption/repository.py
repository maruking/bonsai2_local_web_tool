"""Feature-owned session persistence and bounded SQL search."""
import json
import time
from backend.services.search import result,page


class Repository:
    def __init__(self, database):self.database=database

    def create(self, ident, body, preview):
        now=time.time()
        with self.database.transaction() as con:
            con.execute('INSERT INTO multi_caption_runs(id,source_asset_id,preview_asset_id,filename,created,updated,status,selected_json) VALUES(?,?,?,?,?,?,?,?)',
                        (ident,body['source_asset_id'],preview,body['filename'],now,now,'RUNNING',json.dumps(body['engines'])))
            con.executemany('INSERT INTO multi_caption_engine_results(run_id,engine,status) VALUES(?,?,?)',[(ident,e,'QUEUED') for e in body['engines']])

    def engine(self, ident, engine, status, raw=None, asset=None, error='', duration=None):
        with self.database.transaction() as con:
            con.execute('UPDATE multi_caption_engine_results SET status=?,raw_json=?,raw_asset_id=?,error=?,duration=? WHERE run_id=? AND engine=?',
                        (status,json.dumps(raw or {},ensure_ascii=False),asset,error,duration,ident,engine))

    def get(self, ident):
        with self.database.connect() as con:
            row=con.execute('SELECT * FROM multi_caption_runs WHERE id=?',(ident,)).fetchone()
            if not row:raise ValueError('Caption session not found')
            record=dict(row)
            engines=[dict(r) for r in con.execute('SELECT * FROM multi_caption_engine_results WHERE run_id=? ORDER BY engine',(ident,))]
        for key in ('selected','normalized','outputs','tags','saved'):record[key]=json.loads(record.pop(key+'_json'))
        for engine in engines:engine['raw']=json.loads(engine.pop('raw_json'))
        record['engines']=engines
        return record

    def finish(self, ident, status, normalized, outputs):
        for engine in normalized.get('engines',{}).values():
            if engine['status'] in ('QUEUED','RUNNING'):engine['status']=status
        with self.database.transaction() as con:
            con.execute('UPDATE multi_caption_engine_results SET status=? WHERE run_id=? AND status IN (\'QUEUED\',\'RUNNING\')',(status,ident))
            con.execute('UPDATE multi_caption_runs SET status=?,normalized_json=?,outputs_json=?,updated=?,version=version+1 WHERE id=?',
                        (status,json.dumps(normalized,ensure_ascii=False),json.dumps(outputs,ensure_ascii=False),time.time(),ident))

    def edit(self, ident, version, values):
        with self.database.transaction() as con:
            changed=con.execute('UPDATE multi_caption_runs SET outputs_json=?,notes=?,tags_json=?,character_id=?,workflow_id=?,updated=?,version=version+1 WHERE id=? AND version=? AND status<>\'RUNNING\'',
                                (json.dumps(values['outputs'],ensure_ascii=False),values['notes'],json.dumps(values['tags'],ensure_ascii=False),values['character_id'],values['workflow_id'],time.time(),ident,version)).rowcount
            if not changed:raise ValueError('Session changed or is running; reopen before saving')
        return self.get(ident)

    def link(self, ident, prompt_id, variant):
        with self.database.transaction() as con:
            saved=json.loads(con.execute('SELECT saved_json FROM multi_caption_runs WHERE id=?',(ident,)).fetchone()[0])
            saved.append(dict(prompt_id=prompt_id,variant=variant))
            con.execute('UPDATE multi_caption_runs SET saved_json=?,updated=? WHERE id=?',(json.dumps(saved),time.time(),ident))

    def search(self, q):
        clause='';args=[]
        for word in q.text.split():
            clause+=' AND (instr(lower(r.filename||r.notes||r.tags_json||r.outputs_json),lower(?))>0 OR EXISTS(SELECT 1 FROM multi_caption_engine_results e WHERE e.run_id=r.id AND instr(lower(e.raw_json),lower(?))>0))'
            args.extend([word,word])
        with self.database.connect() as con:
            rows=[dict(r) for r in con.execute("SELECT r.id,r.filename,r.created,r.status,r.selected_json,r.saved_json,r.notes,json_extract(r.outputs_json,'$.recommended_prompt') AS recommended FROM multi_caption_runs r WHERE 1=1"+clause+' ORDER BY r.created DESC LIMIT ? OFFSET ?',(*args,q.limit+1,q.offset))]
        return page([result('multi_caption','multi_caption',r['id'],r['filename'],r['recommended'] or r['notes'],'caption_session',metadata=dict(status=r['status'],created=r['created'],engines=json.loads(r['selected_json']),saved_prompt_count=len(json.loads(r['saved_json'])))) for r in rows],q)
