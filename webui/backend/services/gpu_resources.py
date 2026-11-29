"""Conservative admission and resource leases. Never stops external processes."""
from contextlib import contextmanager
import subprocess,threading,time,uuid
from backend.adapters.platform import gpu,FLAGS
from backend.services.job_context import checkpoint

def hardware():
    sample=gpu()
    try:
        text=subprocess.check_output(['nvidia-smi','--query-compute-apps=pid,process_name,used_gpu_memory','--format=csv,noheader,nounits','-i','0'],text=True,timeout=5,creationflags=FLAGS)
        processes=[]
        for line in text.splitlines():
            values=[x.strip() for x in line.split(',')]
            if len(values) != 3 or not values[0].isdigit():continue
            processes.append(dict(pid=int(values[0]),name=values[1],used_mib=int(values[2]) if values[2].isdigit() else None))
        return dict(gpu=sample,processes=processes,process_query_known=True)
    except Exception:return dict(gpu=sample,processes=[],process_query_known=False)
class ResourceManager:
    def __init__(self,config,provider=hardware,*,memory_provider=None):
        self.config=config;self.provider=provider;self.lock=threading.RLock();self.leases={};self.runtime=None
        self.memory_provider = memory_provider or (gpu if provider is hardware else lambda: provider()['gpu'])
        self.sample={'gpu':{},'processes':[],'process_query_known':False};self.sample_at=0;self.refresh_lock=threading.Lock()
    def refresh(self):
        if not self.refresh_lock.acquire(False):return
        try:
            sample=self.provider()
            with self.lock:self.sample=sample;self.sample_at=time.time()
        except Exception:
            with self.lock:self.sample={'gpu':{},'processes':[],'process_query_known':False};self.sample_at=time.time()
        finally:self.refresh_lock.release()
    def snapshot(self):
        with self.lock:
            sample=dict(self.sample);leases=[dict(v) for v in self.leases.values()];stamp=self.sample_at
        owned=self.runtime.cached_pid() if self.runtime else None
        external=[v for v in sample['processes'] if v['pid']!=owned]
        sample.update(leases=leases,observed_at=stamp,owned_runtime_pid=owned,
            external_processes=external,
            note='Admission uses free VRAM. Process accounting is diagnostic and can be incomplete on WDDM.')
        return sample

    def capacity_reason(self, gpu_state, requirement, *, reuse=False):
        free = gpu_state.get('free_mib')
        total = gpu_state.get('total_mib')
        if type(free) is not int or type(total) is not int or not 0 <= free <= total or total == 0:
            return 'Waiting for GPU: board memory telemetry unavailable'
        estimate = requirement.get('estimated_vram_mb')
        if requirement.get('runtime_id') == 'bonsai':
            cold = self.config['bonsai_estimated_vram_mb']
            estimate = self.config['bonsai_reuse_vram_mb'] if reuse else max(cold, estimate if type(estimate) is int else 0)
        if type(estimate) is not int or estimate < 0:
            return 'Waiting for GPU: resource estimate unknown'
        needed = estimate + self.config['gpu_safety_margin_mib']
        if free < needed:
            return f'Insufficient VRAM: required {needed} MiB, free {free} MiB, shortfall {needed-free} MiB'
        return ''

    def ensure_capacity(self, requirement, *, reuse=False):
        """Recheck board VRAM immediately before starting work under an existing lease."""
        try:
            sample = self.memory_provider()
        except Exception as exc:
            raise ValueError('Waiting for GPU: board memory telemetry unavailable') from exc
        reason = self.capacity_reason(sample, requirement, reuse=reuse)
        if reason:
            raise ValueError(reason)
        return sample

    def try_acquire(self,owner,requirement):
        with self.lock:
            if owner in self.leases:self.leases[owner]['references']+=1;return True,''
            if self.leases:return False,'Waiting for GPU: Workbench resource lease active'
            if time.time()-self.sample_at>10:return False,'Waiting for GPU: board memory telemetry unavailable'
            active=bool(self.runtime and self.runtime.active())
            reuse=active and requirement.get('runtime_id')=='bonsai'
            reason=self.capacity_reason(self.sample['gpu'],requirement,reuse=reuse)
            if reason:return False,reason
            if active and self.runtime.status().get('external_usage') is not False:return False,'Waiting for GPU: runtime requests busy or unknown'
            self.leases[owner]=dict(id=uuid.uuid4().hex,owner_job_id=owner,device='cuda:0',acquired_at=time.time(),last_activity=time.time(),requirement=requirement,references=1)
            return True,''
    def release(self,owner):
        with self.lock:
            lease=self.leases.get(owner)
            if lease:
                lease['references']-=1
                if not lease['references']:del self.leases[owner]
    @contextmanager
    def acquire(self,owner,requirement,timeout=120):
        began=time.monotonic()
        while True:
            checkpoint()
            if time.time()-self.sample_at>2:self.refresh()
            ok,reason=self.try_acquire(owner,requirement)
            if ok:break
            if time.monotonic()-began>timeout:raise ValueError(reason)
            time.sleep(.1)
        try:yield
        finally:self.release(owner)
