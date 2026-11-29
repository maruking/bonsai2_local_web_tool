"""Persistent, bounded dispatch. Feature operations register handlers and descriptors."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import json,os,threading,time,uuid
from backend.repositories.jobs import JobRepository,TERMINAL
from backend.services.job_context import CURRENT,JobCancelled,JobInterrupted
@dataclass
class Operation:
    handler:object
    describe:object
    prepare:object
    snapshot:object
    safe_retry:bool=False
class JobContext:
    def __init__(self,service,job):self.service=service;self.job=job;self.id=job['id'];self._last_check=0
    def check(self):
        if self.service.stopping.is_set():raise JobInterrupted('Workbench shutdown; no automatic retry')
        with self.service.cancel_guard:
            if self.id in self.service.cancel_signals:raise JobCancelled('Worker acknowledged cancellation')
        if time.monotonic()-self._last_check>.1:
            self._last_check=time.monotonic()
            if self.service.repository.get(self.id)['cancel_requested']:raise JobCancelled('Worker acknowledged cancellation')
    def progress(self,value=None,message='',event=None):
        self.service.repository.update(self.id,value,message,event)
    def output(self,asset,role='result'):
        self.check();self.service.repository.link_output(self.id,asset['id'],role)
        return asset
class JobService:
    def __init__(self,database,resources,config,assets=None):
        self.repository=JobRepository(database,config['event_limit_per_job']);self.resources=resources;self.config=config;self.assets=assets
        self.operations={};self.stopping=threading.Event();self.owner=json.dumps({'pid':os.getpid(),'started_at':time.time(),'incarnation':uuid.uuid4().hex})
        self.pools={lane:ThreadPoolExecutor(max_workers=config[lane+'_workers'],thread_name_prefix='maru-'+lane) for lane in ('cpu','io','gpu')}
        self.cancel_signals=set();self.cancel_guard=threading.Lock()
        self.futures={};self.guard=threading.Lock();self.thread=None;self.instance_file=None
    def register(self,feature,operation,handler,*,describe=None,prepare=None,snapshot=None,safe_retry=False):
        key=(feature,operation)
        if key in self.operations:raise ValueError('Duplicate job operation')
        self.operations[key]=Operation(handler,describe or (lambda b:{'lane':'io'}),prepare or (lambda b:dict(b)),snapshot or (lambda b:{}),safe_retry)
    def submit(self,feature,operation,payload,key=None):
        if self.stopping.is_set():raise ValueError('Workbench is shutting down')
        spec=self.operations.get((feature,operation))
        if not spec:raise ValueError('Job operation unavailable')
        if not isinstance(payload,dict):raise ValueError('Job input must be an object')
        if key is not None and (not isinstance(key,str) or not 1<=len(key)<=200):raise ValueError('Invalid idempotency key')
        prepared=spec.prepare(payload);resource=spec.describe(prepared)
        if resource.get('lane') not in self.pools:raise ValueError('Invalid worker lane')
        runtime={'runtime_id':resource.get('runtime_id'),'model_id':resource.get('model_id')}
        return self.repository.submit(feature,operation,prepared,resource,runtime,{'jobs':self.config,'feature':spec.snapshot(prepared),'safe_retry':spec.safe_retry},key,self.config['queue_limit'])
    def public(self,job):
        # Input/config may contain local paths and CDN URLs; not needed in list DTOs.
        return {k:v for k,v in job.items() if k not in ('input','config','idempotency_key')}
    def get(self,ident):return self.public(self.repository.get(ident,True))
    def list(self,**filters):return [self.public(j) for j in self.repository.list(**filters)]
    def summary(self):return self.repository.summary()
    def output_file(self,ident,asset_id):
        job=self.repository.get(ident,True)
        if asset_id not in {o['asset_id'] for o in job['outputs']}:raise ValueError('Asset is not linked to this Job')
        return self.assets.file_path(asset_id)
    def cancel(self,ident):
        # Signal before the durable write: an index transaction can hold SQLite's
        # writer lock while its checkpoints need to observe this cancellation.
        with self.cancel_guard:self.cancel_signals.add(ident)
        try:
            self.repository.cancel(ident)
            return self.get(ident)
        finally:
            with self.cancel_guard:self.cancel_signals.discard(ident)
    def retry(self,ident):
        job=self.repository.get(ident);spec=self.operations.get((job['feature_id'],job['operation_id']))
        if job['status'] not in TERMINAL or not spec or not spec.safe_retry:raise ValueError('Manual retry not safe for this operation')
        return self.submit(job['feature_id'],job['operation_id'],job['input'])
    def start(self):
        # Reject a second dispatcher before touching live jobs owned by another process.
        path=self.repository.database.path.with_suffix('.jobs.lock')
        self.instance_file=path.open('a+b')
        if path.stat().st_size==0:self.instance_file.write(b'0');self.instance_file.flush()
        self.instance_file.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(self.instance_file.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(self.instance_file.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except Exception:
            self.instance_file.close();self.instance_file=None;raise RuntimeError('Another Job dispatcher owns this database')
        self.repository.recover(self.owner)
        self.thread=threading.Thread(target=self._loop,name='maru-dispatcher',daemon=True);self.thread.start()
    def _loop(self):
        last_heartbeat=0
        while not self.stopping.wait(.2):
            try:
                if time.monotonic()-last_heartbeat>=self.config['heartbeat_seconds']:
                    self.repository.heartbeat(self.owner);self.resources.refresh();last_heartbeat=time.monotonic()
                with self.guard:
                    self.futures={k:v for k,v in self.futures.items() if not v[0].done()}
                    occupied={lane:sum(v[1]==lane for v in self.futures.values()) for lane in self.pools}
                    for job in self.repository.queued():
                        lane=job['resource']['lane']
                        if occupied[lane]>=self.config[lane+'_workers']:continue
                        if lane=='gpu':
                            ok,reason=self.resources.try_acquire(job['id'],job['resource'])
                            if not ok:
                                if job['message']!=reason:self.repository.update(job['id'],message=reason,event='waiting_for_gpu')
                                continue
                        if not self.repository.claim(job['id'],self.owner):
                            if lane=='gpu':self.resources.release(job['id'])
                            continue
                        future=self.pools[lane].submit(self._run,self.repository.get(job['id']))
                        self.futures[job['id']]=(future,lane);occupied[lane]+=1
            except Exception as exc:
                self.last_error=str(exc)
    def _run(self,job):
        context=JobContext(self,job);token=CURRENT.set(context)
        before=self.resources.snapshot()
        def finish(status,result=None,error=None,telemetry=None):
            after=self.resources.snapshot()
            stats={'gpu_before':before['gpu'],'gpu_before_observed_at':before['observed_at'],'gpu_after':after['gpu'],'gpu_after_observed_at':after['observed_at'],'measurement_scope':'GPU-wide cached samples; includes other processes','resource_estimate':job['resource'],'estimated_vram_is_advisory':True}
            stats.update(telemetry or {})
            self.repository.finish(job['id'],status,result,error=error,telemetry=stats)
        try:
            context.check();context.progress(None,'Processing','processing')
            spec=self.operations[(job['feature_id'],job['operation_id'])]
            if job['resource']['lane']=='gpu' and job['resource'].get('runtime_id')!='bonsai':
                self.resources.ensure_capacity(job['resource'])
                context.check()
            result=spec.handler(context,job['input'])
            context.check()
            if isinstance(result,dict) and result.get('error'):
                finish('failed',result,error=result['error']);return
            summary=result.get('result',result) if isinstance(result,dict) else {}
            summary={**summary,**summary.get('metrics',{})} if isinstance(summary,dict) else {}
            telemetry={k:summary[k] for k in ('ttft_seconds','tokens_per_second','startup','inference_seconds','total_seconds','backend','load_seconds','provider','worker_exited') if isinstance(summary,dict) and k in summary}
            finish('succeeded',result,telemetry=telemetry)
        except JobCancelled as exc:finish('cancelled',error=str(exc))
        except JobInterrupted as exc:finish('interrupted',error=str(exc))
        except BaseException as exc:finish('failed',error=str(exc))
        finally:
            CURRENT.reset(token)
            if job['resource']['lane']=='gpu':self.resources.release(job['id'])
    def wait(self,ident,timeout=660):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            job=self.repository.get(ident)
            if job['status']=='succeeded':return job['result']
            if job['status'] in TERMINAL:raise ValueError(job['error'] or job['status'])
            time.sleep(.1)
        raise ValueError('Job continues in background; inspect Jobs: '+ident)
    def sync(self,feature,operation,payload):return self.wait(self.submit(feature,operation,payload)['id'])
    def stop(self,timeout=25):
        self.stopping.set()
        if self.thread:self.thread.join(timeout=3)
        deadline=time.monotonic()+timeout
        while any(not f.done() for f,l in self.futures.values()) and time.monotonic()<deadline:time.sleep(.1)
        if any(not f.done() for f,l in self.futures.values()):raise RuntimeError('Owned workers still stopping; Workbench has not shut down')
        for pool in self.pools.values():pool.shutdown(wait=False,cancel_futures=True)
        # Remaining handles are never treated as safely terminated. Mark their persisted jobs interrupted.
        self.repository.recover(self.owner)
        if self.instance_file:self.instance_file.close();self.instance_file=None
