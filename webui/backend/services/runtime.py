"""Existing Bonsai lifecycle behind leases; short state lock, separate inference/control locks."""
from contextlib import contextmanager, nullcontext
import uuid
from backend.services.job_context import current,checkpoint,progress
import json
import threading
import time
from backend.core.config import RESULTS, VERSION
from backend.adapters.platform import gpu, ps, metrics, owned_status

class Manager:
    def __init__(self, settings, projector, watch=True):
        self.settings = settings
        self.projector = projector
        self.lock = threading.RLock()
        self.control_lock = threading.RLock()
        self.inference_lock = threading.Lock()
        self.leases = {}
        self.resources = None
        self._own = {'bonsai_status':'UNKNOWN','gpu_name':'Unknown','vram_used_mib':0,'vram_free_mib':0,'vram_total_mib':0,'server_pid':None}
        self.loaded_model_id = None
        self._observed_at = 0
        self.external_usage = None
        self.last_activity = time.monotonic()
        self.last_counters = None
        self.busy = 0
        self.last_start = None
        self.last_release = None
        self.last_error = None
        self.done = threading.Event()
        if watch:
            self.refresh()
            threading.Thread(target=self.watch_idle, daemon=True).start()

    def active(self):
        with self.lock:return self._own['bonsai_status'] == 'ACTIVE'

    def _start(self, vision=False, selection=None, recovering=False):
        with self.control_lock:
            projector = selection['projector_path'] if selection else self.projector()
            projector_exists = projector is not None and projector.is_file()
            if vision and not projector_exists:
                raise ValueError('Vision projector is missing: ' + str(projector))
            self.refresh()
            if self.active():
                from backend.services.anima_models import read, rooted
                from backend.core.config import PROJECT
                from pathlib import Path
                state = read(RESULTS / 'server-state.json')
                baseline = read(PROJECT / 'config/baseline.json')
                root = Path(read(PROJECT / 'config/storage/locations.json')['model_runtime_root'])
                expected = selection['path'] if selection else rooted(root, baseline['model'])
                expected_projector = str(projector) if projector_exists else ''
                loaded_mtp = state.get('mtp', '--spec-type draft-mtp' in state.get('command', ''))
                expected_mtp = selection['mtp'] if selection else bool(baseline.get('spec_type'))
                mismatch = (Path(state['model']).resolve() != expected.resolve() or
                            Path(state['runtime']).resolve() != rooted(root, baseline['runtime']) or
                            state.get('context') != baseline['context'] or loaded_mtp != expected_mtp or
                            ((vision or selection) and str(state.get('projector') or '').casefold() != expected_projector.casefold()))
                if mismatch:
                    current_metrics = metrics()
                    with self.lock:
                        if self.busy > 1 or len(self.leases) > 1:
                            raise ValueError('Runtime has other active leases; not switching')
                    if not current_metrics or current_metrics.get('requests_processing', 0) or current_metrics.get('requests_deferred', 0):
                        raise ValueError('Runtime activity is busy or unknown; not switching')
                    previous = state.get('model_id')
                    # Unknown historical configurations are never automatically restarted.
                    restore = None
                    if Path(state['model']).resolve() == rooted(root, baseline['model']):
                        previous = baseline['model']
                    elif previous:
                        from backend.services.anima_models import resolve
                        restore = resolve(previous, verify=True)
                    else:
                        raise ValueError('Loaded model is not registered; stop it manually when idle')
                    result = json.loads(ps('release_vram.ps1'))
                    self.refresh()
                    if self.active():
                        raise RuntimeError('Previous runtime is still active; not switching')
                    self.last_release = result
                    try:
                        return self._start(vision, selection, recovering=True)
                    except Exception as error:
                        self.last_error = 'Model switch failed: ' + str(error)
                        if not recovering:
                            try:
                                self._start(False, restore, recovering=True)
                            except Exception as recovery_error:
                                self.last_error += '; recovery failed: ' + str(recovery_error)
                        raise RuntimeError(self.last_error) from error
            if self.active():
                current_metrics = metrics()
                if not current_metrics or current_metrics.get('requests_processing', 0) or current_metrics.get('requests_deferred', 0):
                    raise ValueError('Waiting for GPU: runtime requests busy or unknown')
                self.last_activity = time.monotonic()
                self.last_counters = current_metrics
                if self.resources:
                    self.resources.ensure_capacity(self._requirement(), reuse=True)
                return {'already_active': True, 'startup': None}
            before = self.resources.ensure_capacity(dict(self._requirement(), estimated_vram_mb=selection['estimated_vram_mb']) if selection else self._requirement()) if self.resources else gpu()
            started = time.perf_counter()
            try:
                ps('start_bonsai2.ps1', *(['-ModelId', selection['id']] if selection else []),
                   *(['-Projector', str(projector)] if projector_exists else []))
            except RuntimeError as exc:
                # The launcher cleans up the child it started. Let the lease unwind.
                with self.lock:
                    self.last_error = str(exc)
                raise
            self.refresh()
            elapsed = time.perf_counter() - started
            if not self.active():
                raise RuntimeError('Startup returned but owned inference process is not active')
            state = json.loads((RESULTS / 'server-state.json').read_text(encoding='utf-8-sig'))
            after = gpu()
            self.last_activity = time.monotonic()
            self.last_counters = metrics()
            self.last_start = dict(before=before, after=after, launch_seconds=elapsed,
                                   health_seconds=state['launch_to_health_seconds'], pid=state['pid'],
                                   at=time.time())
            (RESULTS / 'last-webui-start.json').write_text(json.dumps(self.last_start, indent=2), encoding='utf-8')
            return {'already_active': False, 'startup': self.last_start}

    def refresh(self):
        # PowerShell/nvidia-smi are outside the state lock. Status reads use this cache.
        own=owned_status()
        loaded = None
        if own['bonsai_status'] == 'ACTIVE':
            try:
                state = json.loads((RESULTS / 'server-state.json').read_text(encoding='utf-8-sig'))
                from pathlib import Path
                loaded = state.get('model_id') or Path(state['model']).name
            except (OSError, ValueError, KeyError):
                pass
        with self.lock:
            self._own=own;self._observed_at=time.time();self.loaded_model_id=loaded
    def cached_pid(self):
        with self.lock:return self._own.get('server_pid')
    def _requirement(self):
        return {'runtime_id':'bonsai','estimated_vram_mb':self.resources.config['bonsai_estimated_vram_mb'] if self.resources else None}
    def start(self,vision=False):
        owner='manual-'+uuid.uuid4().hex
        with (self.resources.acquire(owner,self._requirement()) if self.resources else nullcontext()):
            with self.control_lock:
                with self.lock:
                    if self.leases or self.busy:
                        raise ValueError('Runtime has active leases; not switching')
                return self._start(vision)
    @contextmanager
    def lease(self,vision=False,owner_job_id=None,model_id=None):
        job=current();owner=owner_job_id or (job.id if job else 'chat-'+uuid.uuid4().hex)
        model_id=model_id or (job.job.get('runtime',{}).get('model_id') if job else None) or self.settings()['model']
        selection = None
        if model_id != self.settings()['model']:
            from backend.services.anima_models import resolve
            selection = resolve(model_id, vision=vision, verify=True)
        ident=uuid.uuid4().hex
        requirement=self._requirement()
        if selection: requirement = dict(requirement, estimated_vram_mb=selection['estimated_vram_mb'])
        # Resource admission precedes inference serialization, including dispatcher reservations.
        # Otherwise a Chat waiter can hold inference_lock while a GPU Job holds admission.
        with (self.resources.acquire(owner,requirement) if self.resources else nullcontext()):
            while not self.inference_lock.acquire(timeout=.1):checkpoint()
            try:
                with self.control_lock, self.lock:
                    self.leases[ident]=dict(id=ident,runtime_id='bonsai',model_id=model_id,device='cuda:0',owner_job_id=owner,acquired_at=time.time(),last_activity=time.time(),exclusive=True,resource_estimate=requirement)
                    self.busy+=1
                try:
                    started=self._start(vision, selection) if selection else self._start(vision);checkpoint();progress(None,'Bonsai lease acquired','runtime_acquired')
                    yield started
                finally:
                    with self.lock:self.leases.pop(ident,None);self.busy-=1;self.last_activity=time.monotonic()
                    progress(None,'Bonsai lease released','runtime_released')
            finally:self.inference_lock.release()
    def touch(self):
        with self.lock:
            self.last_activity=time.monotonic()
            for lease in self.leases.values():lease['last_activity']=time.time()

    def stop(self):
        with self.control_lock:
            with self.lock:
                if self.leases or self.busy:raise ValueError('Runtime has active leases; cancel or wait for the jobs first')
            self.refresh()
            if not self.active():return {'already_off':True,'release':None}
            current_metrics=metrics()
            if not current_metrics or current_metrics.get('requests_processing',0) or current_metrics.get('requests_deferred',0):raise ValueError('Runtime activity is busy or unknown; not stopping')
            result=json.loads(ps('release_vram.ps1'));self.refresh()
            if self.active():raise RuntimeError('Inference process still active after stop')
            with self.lock:self.last_release=result;self.last_counters=None
            return {'already_off':False,'release':result}
    def status(self):
        with self.lock:
            own=dict(self._own);cfg=self.settings()
            remain=max(0,int(cfg['idle_timeout_minutes']*60-(time.monotonic()-self.last_activity))) if own['bonsai_status']=='ACTIVE' else None
            return dict(version=VERSION,bonsai=own['bonsai_status'],gpu={'name':own['gpu_name'],'used_mib':own['vram_used_mib'],'free_mib':own['vram_free_mib'],'total_mib':own['vram_total_mib']},server_pid=own['server_pid'],busy=self.busy>0,
                lease_count=len(self.leases),leases=[dict(v) for v in self.leases.values()],model_id=cfg['model'],loaded_model_id=self.loaded_model_id,last_activity_seconds_ago=max(0,time.monotonic()-self.last_activity),observed_at=self._observed_at,
                idle_seconds_remaining=remain,auto_unload=cfg['auto_unload'],idle_timeout_minutes=cfg['idle_timeout_minutes'],external_usage=self.external_usage,
                last_start=self.last_start,last_release=self.last_release,last_error=self.last_error)
    def watch_idle(self):
        while not self.done.wait(self.settings()['status_poll_seconds']):
            try:
                self.refresh()
                if not self.active():
                    with self.lock:self.last_counters=None;self.external_usage=None
                    continue
                current_metrics=metrics()
                if not current_metrics:
                    with self.lock:self.external_usage=None
                    continue
                should_stop=False
                with self.lock:
                    counters=(current_metrics.get('prompt_tokens_total',0),current_metrics.get('tokens_predicted_total',0))
                    previous=None if self.last_counters is None else (self.last_counters.get('prompt_tokens_total',0),self.last_counters.get('tokens_predicted_total',0))
                    if previous is None or counters!=previous:self.last_activity=time.monotonic()
                    self.last_counters=current_metrics
                    self.external_usage=bool(current_metrics.get('requests_processing',0) or current_metrics.get('requests_deferred',0))
                    should_stop=self.settings()['auto_unload'] and not self.busy and not self.leases and not self.external_usage and time.monotonic()-self.last_activity>=self.settings()['idle_timeout_minutes']*60
                if should_stop:self.stop()
            except Exception as exc:
                with self.lock:self.last_error=str(exc)
