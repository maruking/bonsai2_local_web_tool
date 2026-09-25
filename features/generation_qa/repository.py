import json,time
from backend.services.search import result,page
from .issues import candidate

def dump(v):return json.dumps(v,ensure_ascii=False,allow_nan=False)
class Repository:
 def __init__(self,database):self.database=database
 def create(self,ident,body,preview,metrics,context,issues):
  now=time.time();decision=candidate(issues)
  with self.database.transaction() as con:con.execute('INSERT INTO generation_qa_runs(id,source_asset_id,preview_asset_id,filename,mode,created,updated,metrics_json,context_json,issues_json,candidate,decision,analyzer_version) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(ident,body['source_asset_id'],preview,body['filename'],body['mode'],now,now,dump(metrics),dump(context),dump(issues),decision,decision,'generation_qa/1.0'))
  return self.get(ident)
 def get(self,ident):
  with self.database.connect() as con:
   row=con.execute('SELECT * FROM generation_qa_runs WHERE id=?',(ident,)).fetchone()
   if not row:raise ValueError('QA not found')
   r=dict(row);r['observations']=[dict(x) for x in con.execute('SELECT job_id,created,model,raw_text,parsed_json FROM generation_qa_observations WHERE run_id=? ORDER BY created',(ident,))]
  for k in ('metrics','context','issues'):r[k]=json.loads(r.pop(k+'_json'))
  for o in r['observations']:o['parsed']=json.loads(o.pop('parsed_json'))
  return r
 def ai_start(self,ident,job_id):
  with self.database.transaction() as con:
   n=con.execute("UPDATE generation_qa_runs SET ai_status='RUNNING',ai_error='',ai_job_id=?,updated=?,version=version+1 WHERE id=? AND ai_status NOT IN ('RUNNING','SUCCEEDED')",(job_id,time.time(),ident)).rowcount
   if not n:raise ValueError('Semantic QA already completed or running. Create a new Technical QA for another run.')
 def recover(self,ident):
  with self.database.transaction() as con:con.execute("UPDATE generation_qa_runs SET ai_status='INTERRUPTED',ai_error='Previous semantic Job terminated',version=version+1 WHERE id=? AND ai_status='RUNNING'",(ident,))
 def ai_finish(self,ident,job_id,model,raw,parsed,status,error=''):
  with self.database.transaction() as con:
   row=dict(con.execute('SELECT * FROM generation_qa_runs WHERE id=?',(ident,)).fetchone());issues=json.loads(row['issues_json'])
   if status=='SUCCEEDED':issues+=parsed['issues']
   chosen=candidate(issues,status=='SUCCEEDED');decision=row['decision'] if row['decision_manual'] else chosen
   con.execute('INSERT INTO generation_qa_observations VALUES(?,?,?,?,?,?)',(job_id,ident,time.time(),model,raw,dump(parsed)))
   con.execute('UPDATE generation_qa_runs SET issues_json=?,summary=?,candidate=?,decision=?,ai_status=?,ai_error=?,version=version+1,updated=? WHERE id=?',(dump(issues),parsed.get('summary',''),chosen,decision,status,error[:2000],time.time(),ident))
 def save(self,ident,version,overrides,decision,notes):
  with self.database.transaction() as con:
   row=con.execute('SELECT * FROM generation_qa_runs WHERE id=?',(ident,)).fetchone()
   if not row or row['version']!=version:raise ValueError('QA changed; reopen before saving')
   if row['ai_status']=='RUNNING':raise ValueError('Wait for or cancel AI analysis before saving')
   issues=json.loads(row['issues_json']);valid={i['id'] for i in issues}
   if set(overrides)-valid:raise ValueError('Unknown Issue ID')
   for i in issues:
    if i['id'] in overrides:
     value=overrides[i['id']];i['status']=value['status'];i['override_severity']=value['severity'];i['override_source']='USER_RULE'
   chosen=candidate(issues,row['ai_status']=='SUCCEEDED');manual=decision!='AUTO'
   con.execute('UPDATE generation_qa_runs SET issues_json=?,candidate=?,decision=?,decision_manual=?,notes=?,version=version+1,updated=? WHERE id=?',(dump(issues),chosen,decision if manual else chosen,int(manual),notes,time.time(),ident))
  return self.get(ident)
 def search(self,q):
  clauses=[];args=[]
  for word in q.text.split():clauses.append('instr(lower(filename||decision||mode||notes||context_json||issues_json),lower(?))>0');args.append(word)
  where=' WHERE '+' AND '.join(clauses) if clauses else ''
  with self.database.connect() as con:rows=[dict(r) for r in con.execute('SELECT id,filename,preview_asset_id,created,mode,decision,notes,context_json,issues_json FROM generation_qa_runs'+where+' ORDER BY created DESC LIMIT ? OFFSET ?',(*args,q.limit+1,q.offset))]
  items=[]
  for r in rows:
   c=json.loads(r['context_json']);issues=json.loads(r['issues_json']);high=sum(i.get('override_severity',i['severity'])=='HIGH' and i['status']!='Dismissed' for i in issues)
   items.append(result('generation_qa','generation_qa',r['id'],r['filename'],r['notes'] or r['decision'],'qa_report',metadata=dict(preview_asset_id=r['preview_asset_id'],created=r['created'],mode=r['mode'],decision=r['decision'],high_count=high,character=c.get('character',{}).get('name',''),model=c.get('model',{}).get('filename',c.get('prompt',{}).get('model','')),workflow=c.get('workflow',{}).get('name',''))))
  return page(items,q)

 def character_history(self,cid,offset=0):
  with self.database.connect() as con:
   rows=con.execute("SELECT id FROM generation_qa_runs WHERE json_extract(context_json,'$.character.id')=? ORDER BY created DESC LIMIT 21 OFFSET ?",(cid,offset)).fetchall()
   counts={r[0]:r[1] for r in con.execute("SELECT decision,count(*) FROM generation_qa_runs WHERE json_extract(context_json,'$.character.id')=? GROUP BY decision",(cid,))}
  return dict(items=[self.get(r['id']) for r in rows[:20]],counts=counts,next_offset=offset+20 if len(rows)>20 else None)
