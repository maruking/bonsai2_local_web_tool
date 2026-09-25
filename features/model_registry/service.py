import json,time,uuid,threading
from pathlib import Path
from backend.services.storage import Storage
from backend.services.job_context import JobCancelled,JobInterrupted
from .repository import ModelRepository
from .maintenance import MaintenanceAdapter
from .matching import match

class ModelService:
    def __init__(self,database,config_path,workflow,output_root):
        self.repository=ModelRepository(database);self.config_path=Path(config_path);self.workflow=workflow
        self.adapter=MaintenanceAdapter(output_root);self.lock=threading.Lock();self.match_lock=threading.Lock()
    def config(self):return json.loads(self.config_path.read_text(encoding='utf-8'))
    def reconcile(self):
        with self.match_lock:
            rows=self.repository.locations();aliases=self.repository.aliases();overview=self.repository.overview()
            states={s['code']:s['availability'] for s in overview['storages']}
            for s in self.config()['storages']:states.setdefault(s['code'],'UNKNOWN')
            results=[]
            for ref in self.workflow.references():
                m=match(ref,rows,aliases,states)
                for location in m['locations'] or [None]:
                    results.append((ref['reference_id'],ref['workflow_id'],ref['workflow_name'],ref['raw_filename'],location['model_id'] if location else None,location['id'] if location else None,m['match_type'],m['status'],m['confidence']))
            self.repository.replace_matches(results)
    def workflow_models(self,workflow_id):
        rows=self.repository.locations();aliases=self.repository.aliases();states={s['code']:s['availability'] for s in self.repository.overview()['storages']}
        for s in self.config()['storages']:states.setdefault(s['code'],'UNKNOWN')
        return [match(r,rows,aliases,states) for r in self.workflow.references() if r['workflow_id']==workflow_id]
    def match_references(self, references):
        """Match a selected workflow snapshot against cached registry data; no scan/hash."""
        rows=self.repository.locations();aliases=self.repository.aliases()
        states={s['code']:s['availability'] for s in self.repository.overview()['storages']}
        for s in self.config()['storages']:states.setdefault(s['code'],'UNKNOWN')
        return [match(ref,rows,aliases,states) for ref in references]
    def run(self,ctx,body):
        if not self.lock.acquire(False):raise ValueError('Model maintenance already running')
        cfg=getattr(ctx,'job',{}).get('config',{}).get('feature') or self.config()
        mode=body.get('mode','quick');ident=uuid.uuid4().hex;codes=body.get('targets') or [s['code'] for s in cfg['storages']]
        counts={};reports=[];status='SUCCEEDED';errors=[]
        self.repository.run_start(ident,getattr(ctx,'id',None),mode,codes)
        try:
            available=[]
            storage=Storage(overrides={'model_'+s['code']:s['path'] for s in cfg['storages'] if s.get('path')})
            for s in cfg['storages']:
                if s['code'] not in codes:continue
                ctx.check()
                if not s.get('path'):self.repository.storage(s['code'],'UNKNOWN','Not configured');continue
                try:
                    if not storage.root('model_'+s['code']).is_dir():raise OSError('Storage root unavailable')
                    self.repository.storage(s['code'],'AVAILABLE');available.append(s)
                except OSError as exc:self.repository.storage(s['code'],'OFFLINE',str(exc));errors.append(s['code']+': '+str(exc))
            if available:
                ctx.progress(None,'Existing maintenance scripts: '+mode)
                data=self.adapter.run(cfg,available,mode,ident,ctx.check);reports=data['reports']
                for s in available:
                    if data['storages'].get(s['code'])!='AVAILABLE':
                        self.repository.storage(s['code'],'OFFLINE','Storage disappeared during scan; cache retained');errors.append(s['code']+': unavailable during scan');continue
                    rows=[r for r in data['files'] if r['StorageCode']==s['code']]
                    counts[s['code']]=self.repository.import_rows(s['code'],rows,data['hashes'],data['registry'],data['archives'],mode=='full',ctx.check)
                    self.repository.storage(s['code'],'AVAILABLE',scanned=True)
            self.reconcile();overview=self.repository.overview()
            counts.update(duplicate_groups=overview['duplicate_groups'],archive_candidates=overview['archive_candidates'],hash_known=overview['hash_known'],locations=overview['locations'])
            if errors:status='PARTIAL'
            self.repository.run_end(ident,status,counts,reports,'; '.join(errors))
            return dict(run_id=ident,status=status,counts=counts,errors=errors)
        except (JobCancelled,JobInterrupted) as exc:
            self.repository.run_end(ident,'CANCELLED' if isinstance(exc,JobCancelled) else 'INTERRUPTED',counts,reports,str(exc));raise
        except Exception as exc:
            self.repository.run_end(ident,'FAILED',counts,reports,str(exc));raise
        finally:self.lock.release()
    def settings(self,values=None):
        cfg=self.config()
        if values is not None:
            requested=values.get('storages')
            if not isinstance(requested,list) or {s.get('code') for s in requested}!={s['code'] for s in cfg['storages']}:raise ValueError('Storage codes must remain R4/SB/GD')
            for original in cfg['storages']:
                row=next(s for s in requested if s['code']==original['code'])
                for key in ('path','tier'):
                    if not isinstance(row.get(key),str) or len(row[key])>1000:raise ValueError('Invalid storage setting')
                    original[key]=row[key]
            temporary=self.config_path.with_suffix('.tmp');temporary.write_text(json.dumps(cfg,ensure_ascii=False,indent=2),encoding='utf-8');temporary.replace(self.config_path)
        return cfg
