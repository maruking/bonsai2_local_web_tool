"""Stage 5 bounded workers, cancellation, recovery, runtime and GPU failure fixtures."""
import json,sys,time,threading,tempfile,unittest,hashlib,os
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from data_fixture import migrate,PROJECT
from backend.services.database import DatabaseFactory
from backend.services.jobs import JobService
from backend.services.gpu_resources import ResourceManager
from backend.services.assets import AssetService
from backend.services.storage import Storage
from backend.services.runtime import Manager
from backend.services.tool_process import tools
from backend.core.registry import Registry
from backend.core.routing import RouteTable
CONFIG=json.loads((PROJECT/'config/services/jobs.json').read_text())
class JobTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory(prefix='maru-stage5-');self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
  self.db=DatabaseFactory(self.root/'shared.db');migrate(self.db.path)
  self.sample={'gpu':{'name':'Mock','total_mib':24000,'used_mib':1000,'free_mib':23000},'processes':[],'process_query_known':True}
  self.resources=ResourceManager(dict(CONFIG),lambda:self.sample)
  self.assets=AssetService(self.db,Storage({'jobs':self.root/'outputs','temp':self.root/'staging'}))
  self.service=JobService(self.db,self.resources,dict(CONFIG,heartbeat_seconds=.1),self.assets);self.addCleanup(self.service.stop)
  self.service.start()
 def register(self,name,handler,lane='cpu',**kwargs):
  self.service.register('fixture',name,handler,describe=lambda b:dict(lane=lane,estimated_vram_mb=2048),**kwargs)
 def wait_status(self,ident,status,seconds=8):
  end=time.monotonic()+seconds
  while time.monotonic()<end:
   result=self.service.get(ident)
   if result['status'] in status:return result
   time.sleep(.02)
  self.fail('Timed out: '+repr(result))
 def submit(self,name,input=None,key=None):return self.service.submit('fixture',name,input or {},key)['id']
 def test_handler_exception_and_persisted_summary(self):
  self.register('fail',lambda c,b:(_ for _ in ()).throw(ValueError('fixture handler error')))
  job=self.wait_status(self.submit('fail'),{'failed'})
  self.assertIn('fixture handler error',job['error']);self.assertIn('duration_seconds',job['telemetry']);self.assertTrue(job['heartbeat'])
 def test_owned_worker_process_crash(self):
  self.register('crash',lambda c,b:tools.run([sys.executable,'-c','import sys;sys.exit(7)']))
  job=self.wait_status(self.submit('crash'),{'failed'})
  self.assertIn('Worker failed (7)',job['error']);self.assertIn('worker_exited',[e['event'] for e in job['events']])
 def test_runtime_start_failure_releases_both_leases(self):
  runtime=Manager(lambda:{'model':'bonsai','idle_timeout_minutes':15,'auto_unload':True},lambda:self.root/'projector',watch=False)
  runtime.resources=self.resources;self.resources.runtime=runtime
  def run(c,b):
   with runtime.lease():return {}
  self.register('runtime_fail',run,'gpu')
  with patch.object(runtime,'_start',side_effect=RuntimeError('cold start failed')):
   job=self.wait_status(self.submit('runtime_fail'),{'failed'})
  self.assertIn('cold start failed',job['error']);self.assertEqual(runtime.status()['lease_count'],0)
  self.assertFalse(self.resources.leases)
 def test_gpu_unavailable_and_queue_cancel(self):
  self.sample['process_query_known']=False;self.register('gpu',lambda c,b:{},'gpu');ident=self.submit('gpu')
  time.sleep(.35);job=self.service.get(ident);self.assertEqual(job['status'],'queued');self.assertIn('telemetry',job['message'])
  self.assertEqual(self.service.cancel(ident)['status'],'cancelled')
 def test_external_gpu_wait_then_run_without_kill(self):
  self.sample['processes']=[{'pid':424242,'name':'ComfyUI','used_mib':6000}]
  self.register('gpu',lambda c,b:{'ok':True},'gpu');ident=self.submit('gpu');time.sleep(.35)
  self.assertEqual(self.service.get(ident)['status'],'queued');self.assertIn('External GPU',self.service.get(ident)['message'])
  self.sample['processes']=[];job=self.wait_status(ident,{'succeeded'});self.assertTrue(job['result']['ok'])
 def test_configured_desktop_path_allows_small_usage_but_unknown_waits(self):
  self.resources.config['desktop_process_paths']=['C:/known/Desktop.exe']
  self.sample['processes']=[{'pid':44,'name':'C:/known/Desktop.exe','used_mib':None}];self.resources.refresh()
  self.assertTrue(self.resources.try_acquire('desktop',{'estimated_vram_mb':2048})[0]);self.resources.release('desktop')
  self.sample['processes'][0]['name']='C:/unknown/python.exe';self.resources.refresh()
  self.assertFalse(self.resources.try_acquire('unknown',{'estimated_vram_mb':2048})[0])
 def test_external_runtime_busy_or_unknown_waits(self):
  runtime=SimpleNamespace(cached_pid=lambda:99,active=lambda:True,status=lambda:{'external_usage':True})
  self.resources.runtime=runtime;self.resources.refresh()
  self.assertFalse(self.resources.try_acquire('direct',{'runtime_id':'bonsai','estimated_vram_mb':8192})[0])
  runtime.status=lambda:{'external_usage':None}
  self.assertFalse(self.resources.try_acquire('direct',{'runtime_id':'bonsai','estimated_vram_mb':8192})[0])
  runtime.status=lambda:{'external_usage':False}
  self.assertTrue(self.resources.try_acquire('direct',{'runtime_id':'bonsai','estimated_vram_mb':8192})[0]);self.resources.release('direct')
 def test_unknown_estimate_waits(self):
  self.resources.refresh();ok,reason=self.resources.try_acquire('unknown',{'lane':'gpu','estimated_vram_mb':None});self.assertFalse(ok);self.assertIn('estimate unknown',reason)
 def test_asset_finalize_failure_not_success(self):
  def run(c,b):return c.output(self.assets.store_stream([b'bytes'],'jobs','.txt',source=c.id))
  self.register('asset_fail',run)
  with patch.object(self.assets,'_finalize',side_effect=OSError('finalize fixture')):
   job=self.wait_status(self.submit('asset_fail'),{'failed'})
  self.assertEqual(job['outputs'],[]);self.assertTrue(self.assets.inspect_incomplete())
 def test_success_requires_ready_asset_and_link(self):
  def run(c,b):
   asset=self.assets.store_stream([b'ready'],'jobs','.txt',source=c.id);c.output(asset);return {'asset_id':asset['id']}
  self.register('asset',run);job=self.wait_status(self.submit('asset'),{'succeeded'})
  self.assertEqual(self.assets.get_asset(job['outputs'][0]['asset_id'])['status'],'ready')
  events=[e['event'] for e in job['events']];self.assertLess(events.index('asset_finalized'),events.index('succeeded'))
 def test_cancel_requested_is_not_acknowledged_early(self):
  started=threading.Event();release=threading.Event()
  def run(c,b):started.set();release.wait(5);c.check();return {}
  self.register('slow',run);ident=self.submit('slow');self.assertTrue(started.wait(3))
  try:self.assertEqual(self.service.cancel(ident)['status'],'cancel_requested');self.assertEqual(self.service.get(ident)['status'],'cancel_requested')
  finally:release.set()
  self.wait_status(ident,{'cancelled'})
 def test_cancel_owned_subprocess(self):
  self.register('process',lambda c,b:tools.run([sys.executable,'-c','import time;time.sleep(30)']))
  ident=self.submit('process');self.wait_status(ident,{'running'});time.sleep(.3);self.service.cancel(ident)
  job=self.wait_status(ident,{'cancelled'});self.assertIn('worker_exited',[e['event'] for e in job['events']])
 def test_duplicate_key_and_intentional_repeat(self):
  self.register('idempotent',lambda c,b:{'ok':True});a=self.submit('idempotent',key='stable');b=self.submit('idempotent',key='stable')
  self.assertEqual(a,b);self.assertNotEqual(a,self.submit('idempotent'))
  with self.assertRaises(ValueError):self.submit('idempotent',{'changed':1},key='stable')
 def test_queue_full(self):
  self.service.config['queue_limit']=1;self.sample['process_query_known']=False;self.register('queued',lambda c,b:{},'gpu');self.submit('queued')
  with self.assertRaisesRegex(ValueError,'queue full'):self.submit('queued')
 def test_restart_marks_running_interrupted_no_retry(self):
  self.service.stop();self.register('recover',lambda c,b:{})
  row=self.service.repository.submit('fixture','recover',{}, {'lane':'cpu'},{},{},None,64);self.service.repository.claim(row['id'],'stale-process')
  second=JobService(self.db,self.resources,CONFIG,self.assets)
  try:
   second.start();self.assertEqual(second.get(row['id'])['status'],'interrupted');time.sleep(.3);self.assertEqual(second.get(row['id'])['status'],'interrupted')
  finally:second.stop()
 def test_second_dispatcher_does_not_interrupt_live_jobs(self):
  self.sample['process_query_known']=False;self.register('queued',lambda c,b:{},'gpu');ident=self.submit('queued')
  second=JobService(self.db,self.resources,CONFIG,self.assets)
  with self.assertRaisesRegex(RuntimeError,'Another Job dispatcher'):second.start()
  self.assertEqual(self.service.get(ident)['status'],'queued')
  for pool in second.pools.values():pool.shutdown(wait=False)
 def test_status_does_not_wait_for_inference(self):
  manager=Manager(lambda:{'model':'bonsai','idle_timeout_minutes':15,'auto_unload':True},lambda:self.root/'projector',watch=False)
  entered=threading.Event();release=threading.Event()
  def inference():
   with manager.lease():entered.set();release.wait(4)
  with patch.object(manager,'_start',return_value={'startup':None}):
   worker=threading.Thread(target=inference);worker.start();self.assertTrue(entered.wait(2))
   try:
    began=time.perf_counter();state=manager.status();self.assertLess(time.perf_counter()-began,.1);self.assertEqual(state['lease_count'],1);self.assertTrue(state['busy'])
    with self.assertRaisesRegex(ValueError,'active leases'):manager.stop()
   finally:release.set();worker.join()
  self.assertEqual(manager.status()['lease_count'],0)
 def test_chat_waiting_for_reserved_gpu_does_not_hold_inference_lock(self):
  manager=Manager(lambda:{'model':'bonsai','idle_timeout_minutes':15,'auto_unload':True},lambda:self.root/'projector',watch=False)
  manager.resources=self.resources;self.resources.runtime=manager;self.resources.refresh()
  self.assertTrue(self.resources.try_acquire('reserved-job',{'estimated_vram_mb':8192})[0])
  entered=threading.Event()
  def chat():
   with manager.lease(owner_job_id='chat'):entered.set()
  with patch.object(manager,'_start',return_value={'startup':None}):
   worker=threading.Thread(target=chat);worker.start();time.sleep(.15)
   try:
    self.assertFalse(manager.inference_lock.locked())
    with manager.lease(owner_job_id='reserved-job'):self.assertEqual(manager.status()['lease_count'],1)
   finally:self.resources.release('reserved-job');worker.join(4)
  self.assertTrue(entered.is_set());self.assertFalse(worker.is_alive())
 def test_central_change_fixture(self):
  central=[PROJECT/'webui/app.py',PROJECT/'webui/backend/bootstrap.py',PROJECT/'webui/backend/services/jobs.py',PROJECT/'webui/backend/core/routing.py'];before={str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in central}
  folder=self.root/'features/extension';folder.mkdir(parents=True)
  (folder/'backend.py').write_text("def routes(context):\n    context.jobs.register('extension','cpu',lambda c,b:{'cpu':True},describe=lambda b:{'lane':'cpu'})\n    context.jobs.register('extension','gpu',lambda c,b:{'gpu':True},describe=lambda b:{'lane':'gpu','estimated_vram_mb':1})\n    def asset(c,b):\n        a=context.jobs.assets.store_stream([b'extension'],'jobs','.txt',source=c.id);c.output(a);return {'asset_id':a['id']}\n    context.jobs.register('extension','asset',asset)\n    return []\n")
  manifest=dict(id='extension',version='1.0.0',manifest_version=1,name='Extension',section='system',order=1,page_route='/extension',frontend={'entry':None,'style':[],'template':None},api_prefix='/api/extension',backend_entry='features/extension/backend.py',vram='conditional',operations={},provides=[],requires=[],optional=[],default_enabled=True)
  (folder/'feature.json').write_text(json.dumps(manifest));registry=Registry(self.root).discover();registry.register(SimpleNamespace(jobs=self.service),RouteTable());self.assertFalse(registry.features[0].errors)
  for op in ('cpu','gpu','asset'):self.wait_status(self.service.submit('extension',op,{})['id'],{'succeeded'})
  self.assertEqual(before,{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in central})
if __name__=='__main__':unittest.main()
