import json
from pathlib import Path
from backend.services import uploads
from backend.services.job_context import JobCancelled,JobInterrupted
from .repository import Repository
from .metrics import measure
from .issues import technical_issues,SEVERITIES
from . import semantic

class Service:
 def __init__(self,database,assets,backends,contexts,model):
  self.repository=Repository(database);self.assets=assets;self.backends=backends;self.contexts=contexts;self.model=model
 def policy(self):
  c=self.backends.config();return uploads.UploadPolicy(c['max_image_bytes'],c['max_image_pixels'])
 def source(self,ident):
  meta=self.assets.get_metadata(ident)
  if meta['status']!='ready' or meta['mime'] not in ('image/png','image/jpeg','image/webp'):raise ValueError('Select PNG/JPEG/WebP')
  if self.assets.file_path(ident).stat().st_size>self.policy().max_bytes:raise ValueError('Image exceeds 8 MiB')
  return dict(id=ident,filename=Path(meta['relative_path']).name,sha256=meta['sha256'],url='/api/generation_qa/asset/'+ident)
 def upload(self,body):
  name=uploads.filename(body.get('name'));raw=uploads.decode_base64(body.get('data'),self.policy().max_bytes);im,meta=uploads.decode_image(raw,self.policy())
  suffix={'PNG':'.png','JPEG':'.jpg','WEBP':'.webp'}[meta['format']];asset=self.assets.store_asset(raw,'project_data',suffix,source='generation_qa:'+name)
  return dict(self.source(asset['id']),filename=name)
 def prepare(self,body):
  s=self.source(body['source_asset_id']);context=self.contexts.snapshot(body)
  return dict(source_asset_id=s['id'],filename=uploads.filename(body.get('filename') or s['filename']),mode=body.get('mode','GENERAL'),context=context)
 def technical(self,ctx,body):
  raw=self.assets.read_bytes(body['source_asset_id'])
  ctx.check();ctx.progress(None,'CPU image metrics')
  metrics=measure(raw,self.policy(),self.backends.config()['metric_dimension']);metrics['source_sha256']=self.assets.get_metadata(body['source_asset_id'])['sha256']
  preview=self.assets.store_asset(uploads.preview(raw,self.policy()),'project_data','.png',source=ctx.id,role='qa_preview',kind='derived',parent_id=body['source_asset_id'])
  try:metrics.update(self.backends.faces(self.assets.file_path(preview['id'])))
  except (JobCancelled,JobInterrupted):raise
  except Exception as exc:metrics.update(face_detection='ERROR',face_error=str(exc)[:1000])
  ctx.check();self.repository.create(ctx.id,body,preview['id'],metrics,body['context'],technical_issues(metrics));return dict(run_id=ctx.id)
 def prepare_vision(self,body):
  r=self.repository.get(body['run_id'])
  if r['ai_status'] in ('RUNNING','SUCCEEDED'):raise ValueError('Semantic QA already running/completed; create another Technical QA to repeat')
  if self.backends.availability()['vision']['status']!='AVAILABLE':raise ValueError('Vision not configured')
  semantic.prompt(r)
  return dict(run_id=r['id'])
 def vision(self,ctx,body):
  ident=body['run_id'];r=self.repository.get(ident);self.repository.ai_start(ident,ctx.id);raw='';parsed={};status='ERROR';error=''
  try:
   ctx.check();ctx.progress(None,'Bonsai semantic observations')
   result=self.backends.vision(self.assets.read_bytes(r['preview_asset_id']),semantic.prompt(r),semantic.SYSTEM);raw=result['output'];ctx.check()
   parsed=semantic.parse(raw,r['context']);status='SUCCEEDED'
  except (JobCancelled,JobInterrupted) as exc:status='CANCELLED' if isinstance(exc,JobCancelled) else 'INTERRUPTED';error=str(exc);raise
  except Exception as exc:error=str(exc);raise
  finally:self.repository.ai_finish(ident,ctx.id,self.model,raw,parsed,status,error)
  return dict(run_id=ident)
 def get(self,ident,jobs=None):
  r=self.repository.get(ident)
  # Abrupt process termination is visible; previously measured data remains usable.
  if r['ai_status']=='RUNNING' and jobs:
   job=jobs.get(r['ai_job_id'])
   if job['status'] in ('interrupted','failed','cancelled','succeeded'):
    self.repository.recover(ident);r=self.repository.get(ident)
  return r
 def save(self,body):
  overrides=body.get('overrides',{});decision=body.get('decision','AUTO');notes=body.get('notes','')
  if decision not in ('PASS','REVIEW','RETRY','AUTO') or not isinstance(notes,str) or len(notes)>8000 or not isinstance(overrides,dict):raise ValueError('Invalid QA edits')
  for v in overrides.values():
   if not isinstance(v,dict) or v.get('status') not in ('Accepted','Dismissed') or v.get('severity') not in SEVERITIES:raise ValueError('Invalid issue override')
  return self.repository.save(body['id'],body['version'],overrides,decision,notes)
