import json,time,uuid

class Repository:
 def __init__(self,database):self.database=database
 def create(self,package):
  ident=uuid.uuid4().hex
  with self.database.transaction() as con:con.execute('INSERT INTO workflow_analyses VALUES(?,?,?,?,?,?)',(ident,package['workflow_id'],package['workflow_hash'],1,time.time(),json.dumps(package,ensure_ascii=False)))
  return self.get(ident)
 def get(self,ident):
  with self.database.connect() as con:
   row=con.execute('SELECT * FROM workflow_analyses WHERE id=?',(ident,)).fetchone()
   if not row:raise ValueError('Analysis not found')
   r=dict(row);r['package']=json.loads(r.pop('package_json'))
   r['explanations']=[dict(x) for x in con.execute('SELECT id,created,question,explanation,model FROM workflow_analysis_explanations WHERE analysis_id=? ORDER BY created',(ident,))]
   r['parameter_notes']=[dict(x) for x in con.execute('SELECT parameter_id,note,suggested FROM workflow_parameter_notes WHERE analysis_id=?',(ident,))]
  return r
 def history(self,workflow_id,offset=0):
  with self.database.connect() as con:return [dict(r) for r in con.execute('SELECT id,workflow_id,workflow_hash,created,analysis_version FROM workflow_analyses WHERE workflow_id=? ORDER BY created DESC LIMIT 21 OFFSET ?',(workflow_id,max(0,int(offset))))]
 def explanation(self,job_id,ident,question,text,model,context):
  with self.database.transaction() as con:con.execute('INSERT INTO workflow_analysis_explanations VALUES(?,?,?,?,?,?,?)',(job_id,ident,time.time(),question,text,model,json.dumps(context,ensure_ascii=False)))
 def note(self,ident,parameter_id,note,suggested):
  with self.database.transaction() as con:con.execute('INSERT INTO workflow_parameter_notes VALUES(?,?,?,?) ON CONFLICT(analysis_id,parameter_id) DO UPDATE SET note=excluded.note,suggested=excluded.suggested',(ident,parameter_id,note,suggested))
