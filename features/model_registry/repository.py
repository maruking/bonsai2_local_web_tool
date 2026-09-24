"""Model Registry owns identities, locations, metadata and maintenance history."""
import json,time,uuid,unicodedata
from datetime import datetime
from pathlib import PurePosixPath
from backend.services.search import result,page

TYPES={'checkpoints':'checkpoint','diffusion_models':'diffusion_model','unet':'unet','loras':'lora','vae':'vae','text_encoders':'text_encoder','clip':'clip','clip_vision':'clip','controlnet':'controlnet','upscale_models':'upscale_model','embeddings':'embedding','ipadapter':'ipadapter'}
def normalize(value):return unicodedata.normalize('NFKC',str(value).replace('\\','/').split('/')[-1]).strip().casefold()
def timestamp(value):
    if not value:return None
    try:return datetime.fromisoformat(str(value).replace('Z','+00:00')).timestamp()
    except ValueError:return None

class ModelRepository:
    def __init__(self,database):self.database=database
    def storage(self,code,availability,error='',scanned=False):
        now=time.time()
        with self.database.transaction() as con:
            con.execute('''INSERT INTO model_storage_state VALUES(?,?,?,?,?) ON CONFLICT(code) DO UPDATE SET
                availability=excluded.availability,last_checked=excluded.last_checked,error=excluded.error,
                last_scan=CASE WHEN ? THEN excluded.last_scan ELSE model_storage_state.last_scan END''',
                (code,availability,now,now if scanned else None,error,scanned))
    def locations(self):
        with self.database.connect() as con:
            return [dict(r) for r in con.execute('''SELECT l.*,m.sha256,COALESCE(s.availability,'UNKNOWN') availability
                FROM model_locations l JOIN registry_models m ON m.id=l.model_id LEFT JOIN model_storage_state s ON s.code=l.storage_code''')]
    def aliases(self):
        with self.database.connect() as con:return [dict(r) for r in con.execute('SELECT * FROM model_aliases')]
    def import_rows(self,code,rows,hashes,registry,archives,full,check):
        now=time.time();counts=dict(scanned=len(rows),new=0,changed=0,unchanged=0,missing=0);seen=set()
        with self.database.transaction() as con:
            for row in rows:
                check();rel=row['RelativePath'].replace('\\','/');seen.add(rel)
                old=con.execute('SELECT * FROM model_locations WHERE storage_code=? AND relative_path=?',(code,rel)).fetchone()
                size=int(row['SizeBytes']);mtime=timestamp(row['ModifiedTimestampUtc']) or 0
                changed=old is not None and (old['size']!=size or old['mtime']!=mtime or old['full_path']!=row['CurrentPath'])
                counts['new' if old is None else 'changed' if changed or old['status']=='MISSING' else 'unchanged']+=1
                h=hashes.get(row['CurrentPath'],{});sha=h.get('SHA256','').lower()
                if h and (int(h['FileSize'])!=size or timestamp(h['ModifiedTimestampUtc'])!=mtime):sha=''
                if old and not changed and not sha:
                    sha=con.execute('SELECT sha256 FROM registry_models WHERE id=?',(old['model_id'],)).fetchone()[0]
                if sha and (len(sha)!=64 or any(c not in '0123456789abcdef' for c in sha)):sha=''
                model=con.execute('SELECT id FROM registry_models WHERE sha256=?',(sha,)).fetchone() if sha else None
                model_id=model[0] if model else (old['model_id'] if old and not changed and not sha else uuid.uuid4().hex)
                con.execute('INSERT OR IGNORE INTO registry_models VALUES(?,?,?)',(model_id,sha or None,now))
                if old and old['model_id']!=model_id:
                    old_hash=con.execute('SELECT sha256 FROM registry_models WHERE id=?',(old['model_id'],)).fetchone()[0]
                    if not old_hash:
                        con.execute('INSERT OR IGNORE INTO model_aliases(alias,model_id,created_at) SELECT alias,?,created_at FROM model_aliases WHERE model_id=?',(model_id,old['model_id']))
                        con.execute('DELETE FROM model_aliases WHERE model_id=?',(old['model_id'],))
                parts=PurePosixPath(rel).parts;override=json.loads(old['overrides_json']) if old else {}
                legacy=registry.get(row['CurrentPath'],{});executed=timestamp(legacy.get('LastExecuted'));referenced=timestamp(legacy.get('LastReferencedInWorkflow'))
                used=executed or referenced;source='EXECUTION_HISTORY' if executed else 'WORKFLOW_REFERENCE' if referenced else 'UNKNOWN'
                if not full and old:
                    if old['last_used_source']=='EXECUTION_HISTORY' and not executed:used=old['last_used'];source=old['last_used_source']
                    elif old['last_used'] and (used is None or old['last_used']>used):used=old['last_used'];source=old['last_used_source']
                record=dict(id=old['id'] if old else uuid.uuid4().hex,model_id=model_id,storage_code=code,full_path=row['CurrentPath'],relative_path=rel,filename=row['FileName'],normalized_filename=normalize(row['FileName']),model_type=override.get('model_type',TYPES.get(parts[0].casefold(),'other') if len(parts)>1 else 'other'),family=override.get('family',parts[1] if len(parts)>2 else ''),subfolder=str(PurePosixPath(rel).parent),extension=PurePosixPath(rel).suffix.lower(),size=size,mtime=mtime,last_seen=now,status='PRESENT',last_used=used,last_used_source=source,last_used_confidence='HIGH' if source=='EXECUTION_HISTORY' else 'MEDIUM' if source=='WORKFLOW_REFERENCE' else 'UNKNOWN',workflow_count=old['workflow_count'] if old else 0,archive_status=('CANDIDATE' if row['CurrentPath'] in archives else 'NOT_CANDIDATE') if full else (old['archive_status'] if old and not changed else 'UNKNOWN'),archive_reason=archives.get(row['CurrentPath'],'') if full else (old['archive_reason'] if old and not changed else ''),notes=old['notes'] if old else legacy.get('Notes',''),overrides_json=json.dumps(override),created_at=old['created_at'] if old else now,updated_at=now)
                keys=list(record);con.execute('INSERT INTO model_locations('+','.join(keys)+') VALUES('+','.join('?' for _ in keys)+') ON CONFLICT(id) DO UPDATE SET '+','.join(k+'=excluded.'+k for k in keys if k not in ('id','created_at')),tuple(record.values()))
            for row in con.execute('SELECT id,relative_path,status FROM model_locations WHERE storage_code=?',(code,)):
                if row['relative_path'] not in seen:
                    if row['status']!='MISSING':counts['missing']+=1
                    con.execute("UPDATE model_locations SET status='MISSING',updated_at=? WHERE id=?",(now,row['id']))
            check()
        return counts
    def replace_matches(self,matches):
        with self.database.transaction() as con:
            con.execute('DELETE FROM model_workflow_matches')
            con.executemany('INSERT INTO model_workflow_matches VALUES(?,?,?,?,?,?,?,?,?)',matches)
            con.execute('''UPDATE model_locations SET workflow_count=(SELECT count(DISTINCT workflow_id)
                FROM model_workflow_matches WHERE location_id=model_locations.id)''')
    def overview(self):
        rows=self.locations();present=[r for r in rows if r['status']=='PRESENT'];hashes={}
        for r in present:
            if r['sha256']:hashes.setdefault(r['sha256'],[]).append(r)
        with self.database.connect() as con:
            storages=[dict(r) for r in con.execute('SELECT * FROM model_storage_state')]
            missing=con.execute("SELECT count(DISTINCT reference_id) FROM model_workflow_matches WHERE status='MISSING'").fetchone()[0]
            matching={r[0]:r[1] for r in con.execute('SELECT status,count(DISTINCT reference_id) FROM model_workflow_matches GROUP BY status')}
        def groups(key):
            out={}
            for r in present:out[r[key] or 'UNKNOWN']=out.get(r[key] or 'UNKNOWN',0)+1
            return out
        return dict(total_models=len({r['model_id'] for r in present}),locations=len(present),size=sum(r['size'] for r in present),storages=storages,counts=groups('storage_code'),types=groups('model_type'),families=groups('family'),duplicate_groups=sum(len(v)>1 for v in hashes.values()),archive_candidates=sum(r['archive_status']=='CANDIDATE' for r in present),last_used_known=sum(r['last_used'] is not None for r in present),hash_known=sum(bool(r['sha256']) for r in present),missing_workflow_models=missing,matching=matching,last_run=self.runs(1))
    def search(self,q):
        where=[];args=[];f=q.filters
        for key,column in [('storage','storage_code'),('type','model_type'),('family','family')]:
            if f.get(key):where.append('l.'+column+'=?');args.append(f[key])
        if f.get('directory'):where.append("substr(l.relative_path,1,length(?))=?");args.extend((f['directory'].strip('/')+'/',)*2)
        effective="CASE WHEN l.status='MISSING' THEN 'MISSING' ELSE COALESCE(s.availability,'UNKNOWN') END"
        if f.get('status'):where.append(effective+'=?');args.append(f['status'])
        if f.get('duplicate'):where.append("m.sha256 IS NOT NULL AND (SELECT count(*) FROM model_locations d WHERE d.model_id=l.model_id AND d.status='PRESENT')>1")
        if f.get('archive'):where.append("l.archive_status='CANDIDATE'")
        if f.get('used')=='used':where.append('l.workflow_count>0')
        if f.get('used')=='unused':where.append('l.workflow_count=0')
        for key,op in [('used_from','>='),('used_to','<=')]:
            if f.get(key):
                t=timestamp(f[key]);
                if t is not None:where.append('l.last_used'+op+'?');args.append(t+(86399 if key=='used_to' else 0))
        hay="l.filename||' '||l.normalized_filename||' '||l.family||' '||l.model_type||' '||l.relative_path||' '||l.storage_code||' '||l.extension||' '||COALESCE(m.sha256,'')||' '||l.notes"
        for word in q.text.split():
            where.append('(instr(lower('+hay+'),lower(?))>0 OR EXISTS(SELECT 1 FROM model_aliases a WHERE a.model_id=l.model_id AND instr(lower(a.alias),lower(?))>0) OR EXISTS(SELECT 1 FROM model_workflow_matches w WHERE w.location_id=l.id AND instr(lower(w.workflow_name),lower(?))>0))');args.extend((word,word,word))
        sort={'used_desc':'l.last_used DESC','used_asc':'l.last_used ASC','size':'l.size DESC','name':'l.filename','modified':'l.mtime DESC','workflows':'l.workflow_count DESC'}.get(f.get('sort'),'l.filename')
        sql='SELECT l.*,m.sha256,'+effective+' effective_status FROM model_locations l JOIN registry_models m ON m.id=l.model_id LEFT JOIN model_storage_state s ON s.code=l.storage_code'+(' WHERE '+' AND '.join(where) if where else '')+' ORDER BY '+sort+',l.id LIMIT ? OFFSET ?'
        with self.database.connect() as con:rows=[dict(r) for r in con.execute(sql,(*args,q.limit+1,q.offset))]
        return page([result('models','model_registry',r['id'],r['filename'],r['storage_code']+' · '+r['model_type']+' · '+r['family']+' · '+r['relative_path'],'model',None,'substring',{k:r[k] for k in ('storage_code','model_type','family','relative_path','size','last_used','last_used_source','workflow_count','effective_status','archive_status','archive_reason','sha256')}) for r in rows],q)
    def detail(self,ident):
        rows=self.locations();row=next((r for r in rows if r['id']==ident),None)
        if row is None:raise ValueError('Model location not found')
        row['aliases']=[a['alias'] for a in self.aliases() if a['model_id']==row['model_id']]
        row['duplicate_locations']=[{k:r[k] for k in ('id','storage_code','full_path','relative_path','size','last_used','workflow_count','status','availability')} for r in rows if r['model_id']==row['model_id'] and r['id']!=ident and row['sha256']]
        with self.database.connect() as con:row['workflows']=[dict(r) for r in con.execute('SELECT DISTINCT workflow_id,workflow_name,status,match_type FROM model_workflow_matches WHERE location_id=?',(ident,))]
        return row
    def edit(self,ident,values):
        row=self.detail(ident);override=json.loads(row['overrides_json'])
        fields={}
        for k in ('model_type','family','notes'):
            if k in values:
                if not isinstance(values[k],str) or len(values[k])>12000:raise ValueError('Invalid metadata')
                fields[k]=values[k]
                if k!='notes':override[k]=values[k]
        aliases=values.get('aliases',row['aliases'])
        if not isinstance(aliases,list) or len(aliases)>100 or any(not isinstance(v,str) or len(v)>500 for v in aliases):raise ValueError('Invalid aliases')
        fields.update(overrides_json=json.dumps(override),updated_at=time.time())
        with self.database.transaction() as con:
            con.execute('UPDATE model_locations SET '+','.join(k+'=?' for k in fields)+' WHERE id=?',(*fields.values(),ident))
            con.execute('DELETE FROM model_aliases WHERE model_id=?',(row['model_id'],))
            con.executemany('INSERT OR IGNORE INTO model_aliases(alias,model_id,created_at) VALUES(?,?,?)',[(normalize(a),row['model_id'],time.time()) for a in aliases if a.strip()])
    def run_start(self,ident,job,mode,targets):
        with self.database.transaction() as con:con.execute('INSERT INTO maintenance_runs(id,job_id,mode,started,status,targets_json) VALUES(?,?,?,?,?,?)',(ident,job,mode,time.time(),'RUNNING',json.dumps(targets)))
    def run_end(self,ident,status,counts,reports,error=''):
        with self.database.transaction() as con:con.execute('UPDATE maintenance_runs SET finished=?,status=?,counts_json=?,reports_json=?,error=? WHERE id=?',(time.time(),status,json.dumps(counts),json.dumps(reports),error,ident))
    def runs(self,limit=50):
        with self.database.connect() as con:rows=[dict(r) for r in con.execute('SELECT * FROM maintenance_runs ORDER BY started DESC LIMIT ?',(min(100,limit),))]
        for r in rows:
            for key in ('counts_json','targets_json','reports_json'):r[key[:-5]]=json.loads(r.pop(key))
            r['duration']=(r['finished']-r['started']) if r['finished'] else None
        return rows
