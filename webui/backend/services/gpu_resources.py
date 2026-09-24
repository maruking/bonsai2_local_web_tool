"""Conservative admission and resource leases. Never stops external processes."""
from contextlib import contextmanager
import json,subprocess,threading,time,uuid
from backend.adapters.platform import gpu,FLAGS
from backend.services.job_context import checkpoint

def hardware():
    sample=gpu()
    try:
        text=subprocess.check_output(['nvidia-smi','--query-compute-apps=pid,process_name,used_gpu_memory','--format=csv,noheader,nounits','-i','0'],text=True,timeout=5,creationflags=FLAGS)
        processes=[]
        for line in text.splitlines():
            values=[x.strip() for x in line.split(',')]
            if not values or not values[0].isdigit():continue
            processes.append(dict(pid=int(values[0]),name=values[1],used_mib=int(values[2]) if values[2].isdigit() else None))
        return dict(gpu=sample,processes=processes,process_query_known=True)
    except Exception:return dict(gpu=sample,processes=[],process_query_known=False)
class ResourceManager:
    def __init__(self,config,provider=hardware):
        self.config=config;self.provider=provider;self.lock=threading.RLock();self.leases={};self.runtime=None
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
        desktop={p.casefold() for p in self.config.get('desktop_process_paths',[])}
        external=[v for v in sample['processes'] if v['pid']!=owned]
        suspect=[v for v in external if v['name'].casefold() not in desktop or (v.get('used_mib') or 0)>self.config['external_vram_floor_mib']]
        sample.update(leases=leases,observed_at=stamp,owned_runtime_pid=owned,
            external_processes=external,blocking_processes=suspect,
            desktop_classification='Explicit local UI executable paths; heuristic, never proof of no compute',
            note='GPU-wide measurements; process accounting can be incomplete on WDDM. Estimates are advisory.')
        return sample
    def try_acquire(self,owner,requirement):
        with self.lock:
            if owner in self.leases:self.leases[owner]['references']+=1;return True,''
            if self.leases:return False,'Waiting for GPU: Workbench resource lease active'
            snap=self.snapshot();gpu_state=snap['gpu']
            if time.time()-self.sample_at>10 or not snap['process_query_known'] or 'free_mib' not in gpu_state:return False,'Waiting for GPU: telemetry unavailable'
            if snap['blocking_processes']:return False,'External GPU usage detected'
            reuse=bool(requirement.get('runtime_id')=='bonsai' and self.runtime and self.runtime.active())
            if self.runtime and self.runtime.active() and self.runtime.status().get('external_usage') is not False:return False,'Waiting for GPU: runtime requests busy or unknown'
            estimate=requirement.get('estimated_vram_mb')
            if estimate is None and not reuse:return False,'Waiting for GPU: resource estimate unknown'
            margin=self.config['gpu_safety_margin_mib']
            needed=margin if reuse else max(self.config['external_vram_floor_mib'],estimate or 0)+margin
            if gpu_state['free_mib']<needed:return False,'Insufficient VRAM; waiting for GPU'
            # Unattributed large usage without our runtime is conservatively considered external.
            if not snap['owned_runtime_pid'] and gpu_state.get('used_mib',0)>self.config['external_vram_floor_mib']:return False,'External GPU usage detected (unattributed memory)'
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
