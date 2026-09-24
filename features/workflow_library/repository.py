"""Workflow-owned SQL. Metadata edits never touch original JSON files."""
import json,time,uuid
from backend.services.search import result,page

EDITABLE={'name','workflow_type','category','description','usage_summary','usage','notes','warnings','recommended_settings','known_issues','tags_json','related_prompt_ids_json','related_character_ids_json'}

class WorkflowRepository:
 def __init__(self,database):self.database=database
 def previous(self,path):
  with self.database.connect() as con:
   row=con.execute('SELECT * FROM workflows WHERE full_path=?',(path,)).fetchone();return dict(row) if row else None
 def rename_candidate(self,digest,seen):
  with self.database.connect() as con:rows=[dict(r) for r in con.execute('SELECT id,full_path FROM workflows WHERE sha256=?',(digest,))]
  candidates=[r for r in rows if r['full_path'] not in seen]
  return candidates[0] if len(rows)==1 and len(candidates)==1 else None
 def upsert(self,file,parsed,check,move_id=None,error=None):
  old=self.previous(file['full_path']);ident=old['id'] if old else (move_id or uuid.uuid4().hex);now=time.time()
  with self.database.transaction() as con:
   check()
   if move_id and not old:con.execute('UPDATE workflows SET full_path=?,relative_path=?,filename=? WHERE id=?',(file['full_path'],file['relative_path'],file['filename'],move_id))
   name=parsed['name'] if parsed else file['filename'].rsplit('.',1)[0]
   parsed_data={k:v for k,v in parsed.items() if k not in ('nodes','models')} if parsed else {}
   record={'id':ident,'root_id':file['root_id'],'full_path':file['full_path'],'relative_path':file['relative_path'],'filename':file['filename'],'name':name,'status':'PARSE_ERROR' if error else 'READY','sha256':file['sha256'],'size':file['size'],'mtime':file['mtime'],'format':parsed['format'] if parsed else None,'format_version':parsed['format_version'] if parsed else None,'workflow_type':parsed['type'] if parsed else 'OTHER','category':'','description':'','usage_summary':'','usage':'','notes':'','warnings':'','recommended_settings':'','known_issues':'','tags_json':'[]','related_prompt_ids_json':'[]','related_character_ids_json':'[]','node_count':parsed['node_count'] if parsed else None,'link_count':parsed['link_count'] if parsed else None,'parsed_json':'','created_at':old['created_at'] if old else now,'last_seen':now,'last_parsed':now,'parse_error':error}
   if old or move_id:
    existing=old or dict(con.execute('SELECT * FROM workflows WHERE id=?',(ident,)).fetchone())
    manual=set(json.loads(existing['parsed_json']).get('_manual_fields',[]))
    parsed_data['_manual_fields']=sorted(manual)
    for key in ('name','workflow_type','category','description','usage_summary','usage','notes','warnings','recommended_settings','known_issues','tags_json','related_prompt_ids_json','related_character_ids_json'):
     if key in ('name','workflow_type') and key not in manual:continue
     record[key]=existing[key]
   record['parsed_json']=json.dumps(parsed_data,ensure_ascii=False)
   keys=list(record);con.execute('INSERT INTO workflows ('+','.join(keys)+') VALUES ('+','.join('?' for _ in keys)+') ON CONFLICT(id) DO UPDATE SET '+','.join(k+'=excluded.'+k for k in keys if k not in ('id','created_at')),tuple(record.values()))
   con.execute('DELETE FROM workflow_models WHERE workflow_id=?',(ident,));con.execute('DELETE FROM workflow_nodes WHERE workflow_id=?',(ident,))
   if parsed:
    for m in parsed['models']:
     check();con.execute('INSERT INTO workflow_models(workflow_id,type,raw_filename,normalized_filename,source_node_id,source_node_type) VALUES(?,?,?,?,?,?)',(ident,m['type'],m['raw_filename'],m['normalized_filename'],m['source_node_id'],m['source_node_type']))
    for n in parsed['nodes']:
     check();con.execute('INSERT OR REPLACE INTO workflow_nodes VALUES(?,?,?,?,?,?)',(ident,n['node_id'],n['node_type'],n['kind'],n['title'],json.dumps(n['connections'])))
   check()
  return ident
 def touch(self,ident,file):
  with self.database.transaction() as con:con.execute('UPDATE workflows SET size=?,mtime=?,last_seen=? WHERE id=?',(file['size'],file['mtime'],time.time(),ident))
 def missing(self,seen):
  with self.database.transaction() as con:
   for row in con.execute('SELECT id,full_path FROM workflows'):
    if row['full_path'] not in seen:con.execute("UPDATE workflows SET status='MISSING' WHERE id=?",(row['id'],))
 def state(self,data=None):
  with self.database.connect() as con:
   if data is not None:con.execute('INSERT OR REPLACE INTO workflow_scan_state VALUES(?,?)',('scan',json.dumps(data)))
   row=con.execute("SELECT value_json FROM workflow_scan_state WHERE id='scan'").fetchone();return json.loads(row[0]) if row else {}
 def status(self):
  with self.database.connect() as con:
   counts={r[0]:r[1] for r in con.execute('SELECT status,count(*) FROM workflows GROUP BY status')}
   return {'counts':counts,'total':sum(counts.values()),'models':con.execute('SELECT count(*) FROM workflow_models').fetchone()[0],'loras':con.execute("SELECT count(*) FROM workflow_models WHERE type='LoRA'").fetchone()[0],'custom_types':con.execute("SELECT count(DISTINCT node_type) FROM workflow_nodes WHERE kind='custom_or_unknown'").fetchone()[0],'folders':con.execute("SELECT count(DISTINCT substr(relative_path,1,length(relative_path)-length(filename)-1)) FROM workflows WHERE instr(relative_path,'/')>0 AND status='READY'").fetchone()[0],'last_scan':{k:v for k,v in self.state().items() if k!='ignored_hashes'}}
 def folders(self):
  with self.database.connect() as con:paths=[r[0] for r in con.execute("SELECT relative_path FROM workflows WHERE status='READY'")]
  found=set()
  for path in paths:
   parts=path.split('/')[:-1]
   for i in range(1,len(parts)+1):found.add('/'.join(parts[:i]))
  return sorted(found)
 def search(self,q):
  where=[];args=[]
  for key,column in [('status','status'),('type','workflow_type'),('category','category')]:
   if q.filters.get(key):where.append('w.'+column+'=?');args.append(q.filters[key])
  if q.filters.get('folder'):
   folder=str(q.filters['folder']).strip('/');where.append("substr(w.relative_path,1,length(?))=?");args.extend((folder+'/',folder+'/'))
  for key,sql in [('has_model','EXISTS(SELECT 1 FROM workflow_models m WHERE m.workflow_id=w.id)'),('has_lora',"EXISTS(SELECT 1 FROM workflow_models m WHERE m.workflow_id=w.id AND m.type='LoRA')"),('has_custom',"EXISTS(SELECT 1 FROM workflow_nodes n WHERE n.workflow_id=w.id AND n.kind='custom_or_unknown')")]:
   if q.filters.get(key):where.append(sql)
  searchable="w.name||' '||w.filename||' '||w.relative_path||' '||w.category||' '||w.workflow_type||' '||w.tags_json||' '||w.description||' '||w.usage_summary||' '||w.notes"
  for term in q.text.split():
   where.append("(instr(lower("+searchable+"),lower(?))>0 OR EXISTS(SELECT 1 FROM workflow_models m WHERE m.workflow_id=w.id AND instr(lower(m.raw_filename),lower(?))>0) OR EXISTS(SELECT 1 FROM workflow_nodes n WHERE n.workflow_id=w.id AND instr(lower(n.node_type),lower(?))>0))");args.extend((term,term,term))
  clause=' WHERE '+' AND '.join(where) if where else ''
  with self.database.connect() as con:rows=[dict(r) for r in con.execute('SELECT w.id,w.name,w.relative_path,w.filename,w.status,w.workflow_type,w.category,w.node_count,w.usage_summary,w.description FROM workflows w'+clause+' ORDER BY w.last_seen DESC,w.id LIMIT ? OFFSET ?',(*args,q.limit+1,q.offset))]
  items=[result('workflows','workflow_library',r['id'],r['name'],r['usage_summary'] or r['description'] or r['relative_path'],'workflow',None,'substring',{'relative_path':r['relative_path'],'filename':r['filename'],'status':r['status'],'type':r['workflow_type'],'category':r['category'],'node_count':r['node_count']}) for r in rows]
  return page(items,q)
 def detail(self,ident,node_offset=0):
  with self.database.connect() as con:
   row=con.execute('SELECT * FROM workflows WHERE id=?',(ident,)).fetchone()
   if not row:raise ValueError('Workflow not found')
   data=dict(row);data['models']=[dict(r) for r in con.execute('SELECT type,raw_filename,normalized_filename,source_node_id,source_node_type,model_registry_id FROM workflow_models WHERE workflow_id=? ORDER BY id',(ident,))]
   nodes=[dict(r) for r in con.execute('SELECT node_id,node_type,kind,title,connections_json FROM workflow_nodes WHERE workflow_id=? ORDER BY rowid LIMIT 101 OFFSET ?',(ident,max(0,int(node_offset))))]
  for key in ('parsed_json','tags_json','related_prompt_ids_json','related_character_ids_json'):data[key[:-5] if key.endswith('_json') else key]=json.loads(data.pop(key))
  for n in nodes:n['connections']=json.loads(n.pop('connections_json'))
  data['nodes']=nodes[:100];data['next_node_offset']=int(node_offset)+100 if len(nodes)>100 else None
  return data
 def edit(self,ident,values):
  fields={k:v for k,v in values.items() if k in EDITABLE}
  if not fields:raise ValueError('No editable fields')
  for key,value in fields.items():
   if key.endswith('_json'):
    if not isinstance(value,list) or len(value)>100 or any(not isinstance(v,str) or len(v)>200 for v in value):raise ValueError('Invalid list')
    fields[key]=json.dumps(value,ensure_ascii=False)
   elif not isinstance(value,str) or len(value)>12000:raise ValueError('Invalid text')
  with self.database.transaction() as con:
   row=con.execute('SELECT parsed_json FROM workflows WHERE id=?',(ident,)).fetchone()
   if not row:raise ValueError('Workflow not found')
   if 'name' in fields or 'workflow_type' in fields:
    parsed=json.loads(row['parsed_json']);manual=set(parsed.get('_manual_fields',[]));manual.update(k for k in ('name','workflow_type') if k in fields);parsed['_manual_fields']=sorted(manual);fields['parsed_json']=json.dumps(parsed,ensure_ascii=False)
   con.execute('UPDATE workflows SET '+','.join(k+'=?' for k in fields)+' WHERE id=?',(*fields.values(),ident))
  return self.detail(ident)
