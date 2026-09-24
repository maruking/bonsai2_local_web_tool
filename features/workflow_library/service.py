"""Read-only filesystem scan, transactional per-workflow import, and safe local views."""
import hashlib,json,threading,time,os
from pathlib import Path
from .parser import parse
from .repository import WorkflowRepository
from backend.services.job_context import JobCancelled,JobInterrupted

class WorkflowService:
 def __init__(self,database,config_path):
  self.repository=WorkflowRepository(database);self.config_path=Path(config_path);self.lock=threading.Lock();self.change_listeners=[]
 def config(self):return json.loads(self.config_path.read_text(encoding='utf-8'))
 def root(self):return Path(self.config()['path']).resolve()
 def status(self):return self.repository.status()
 def scan(self,ctx,body):
  if not self.lock.acquire(False):raise ValueError('Scan already running')
  cfg=getattr(ctx,'job',{}).get('config',{}).get('feature') or self.config();root=Path(cfg['path']).resolve()
  if not root.is_dir():self.lock.release();raise ValueError('Workflow root unavailable; existing records preserved')
  counts=dict(new=0,changed=0,unchanged=0,missing=0,parse_error=0,ignored_non_workflow=0,renamed=0,started_at=time.time());seen=set();ignored={};prior=self.repository.state().get('ignored_hashes',{})
  try:
   files=sorted(p for p in root.rglob('*') if p.suffix.lower()=='.json' and p.is_file() and p.resolve().is_relative_to(root))
   present_paths={str(p.resolve()) for p in files}
   if len(files)>cfg['max_files']:raise ValueError('Workflow file limit exceeded; missing detection skipped')
   for number,path in enumerate(files,1):
    ctx.check();resolved=path.resolve();full=str(resolved);relative=resolved.relative_to(root).as_posix();stat=path.stat()
    if stat.st_size>cfg['max_file_bytes']:
     raw=None;digest='';error='File exceeds configured size limit'
    else:
     raw=path.read_bytes();after=path.stat()
     if (stat.st_mtime_ns,stat.st_size)!=(after.st_mtime_ns,after.st_size):raw=None;digest='';error='Source changed during read; retry refresh'
     else:digest=hashlib.sha256(raw).hexdigest();error=None
    if digest and prior.get(relative)==digest and not body.get('reparse'):
     ignored[relative]=digest;counts['ignored_non_workflow']+=1;continue
    file=dict(root_id=cfg['root_id'],full_path=full,relative_path=relative,filename=path.name,size=stat.st_size,mtime=stat.st_mtime,sha256=digest)
    old=self.repository.previous(full)
    if digest and old and old['sha256']==digest and old['status'] in ('READY','PARSE_ERROR') and not body.get('reparse'):
     seen.add(full);self.repository.touch(old['id'],file);counts['unchanged']+=1;continue
    parsed=None
    if not error:
     try:parsed=parse(raw,path.name)
     except Exception as exc:error=type(exc).__name__+': '+str(exc)[:180]
    if parsed is None and error is None and old is None:
     ignored[relative]=digest;counts['ignored_non_workflow']+=1;continue
    if parsed is None and error is None:error='JSON no longer has a ComfyUI workflow structure'
    seen.add(full);candidate=self.repository.rename_candidate(digest,seen) if digest and not old else None
    if candidate and candidate['full_path'] in present_paths:candidate=None
    try:self.repository.upsert(file,parsed,ctx.check,move_id=candidate['id'] if candidate else None,error=error)
    except (JobCancelled,JobInterrupted):raise
    if error:counts['parse_error']+=1
    elif candidate:counts['renamed']+=1
    else:counts['changed' if old else 'new']+=1
    if number%10==0:ctx.progress(number/len(files),f'Workflow JSON scanned: {number}/{len(files)}')
   ctx.check();before=self.repository.status()['counts'].get('MISSING',0);self.repository.missing(seen);after=self.repository.status()['counts'].get('MISSING',0);counts['missing']=after
   counts.update(finished_at=time.time(),json_files=len(files),workflow_seen=len(seen),ignored_hashes=ignored)
   self.repository.state(counts)
   for listener in self.change_listeners:listener()
   return {k:v for k,v in counts.items() if k!='ignored_hashes'}
  finally:self.lock.release()
 def raw(self,ident,offset=0):
  row=self.repository.detail(ident,0);root=self.root();path=Path(row['full_path']).resolve()
  if not path.is_relative_to(root) or not path.is_file():raise ValueError('Original workflow unavailable')
  offset=max(0,min(int(offset),20_000_000));limit=20000
  with path.open('rb') as f:f.seek(offset);data=f.read(limit+1)
  return {'text':data[:limit].decode('utf-8',errors='replace'),'offset':offset,'next_offset':offset+limit if len(data)>limit else None,'filename':row['filename'],'read_only':True,'current_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'indexed_sha256':row['sha256']}
 def open_folder(self,ident):
  row=self.repository.detail(ident,0);root=self.root();parent=Path(row['full_path']).resolve().parent
  if not parent.is_relative_to(root) or not parent.is_dir():raise ValueError('Folder unavailable')
  if os.name!='nt':raise ValueError('Open Folder is available on Windows only')
  os.startfile(parent)
  return {'opened':True}
