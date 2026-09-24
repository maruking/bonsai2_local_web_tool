"""Isolated storage, identity, matching and existing PowerShell integration tests."""
import csv,hashlib,json,sys,tempfile,unittest,shutil
from pathlib import Path
from types import SimpleNamespace
from data_fixture import migrate,PROJECT
sys.path.insert(0,str(PROJECT))
from backend.services.database import DatabaseFactory
from backend.services.search import Query
from backend.services.job_context import JobCancelled
from backend.services.tool_process import tools
from features.model_registry.repository import ModelRepository
from features.model_registry.matching import match
from features.model_registry.service import ModelService

class ModelRegistryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.home=Path(tmp.name)
        self.db=DatabaseFactory(self.home/'test.db');migrate(self.db.path);self.repo=ModelRepository(self.db)
        self.refs=[];self.workflow=SimpleNamespace(references=lambda:self.refs)
        cfg=json.loads((PROJECT/'config/storage/model_registry.json').read_text(encoding='utf-8'))
        self.roots={}
        for s in cfg['storages']:
            p=self.home/s['code'];p.mkdir();self.roots[s['code']]=p;s['path']=str(p)
        self.workflows=self.home/'workflows';self.workflows.mkdir();cfg['workflow_roots']=[str(self.workflows)]
        # Isolate guard probing from the user's running ComfyUI. Production guard remains unchanged.
        original=Path(cfg['maintenance_root']);fixture_tool=self.home/'maintenance'
        shutil.copytree(original/'scripts',fixture_tool/'scripts');shutil.copytree(original/'config',fixture_tool/'config')
        entry=fixture_tool/'scripts/run_model_maintenance.ps1'
        entry.write_text(entry.read_text(encoding='utf-8-sig').replace('if (Invoke-MaintenanceGuard) { exit 0 }','if ($false) { exit 0 }'),encoding='utf-8-sig')
        cfg['maintenance_root']=str(fixture_tool)
        shutil.copy2(original/'run_model_maintenance.bat',fixture_tool/'run_model_maintenance.bat')
        legacy_path=fixture_tool/'config/model_management.config.json';legacy=json.loads(legacy_path.read_text(encoding='utf-8-sig'))
        legacy.pop('storage_catalog_path',None);legacy['workflow_roots']=[str(self.workflows)];legacy['archive_candidate_min_size_gb']=0
        legacy['model_roots']=[dict(Path=s['path'],StorageCode=s['code'],StorageTier=s['tier'],DefaultStatus='ACTIVE' if s['code']=='R4' else 'COLD') for s in cfg['storages']]
        legacy_path.write_text(json.dumps(legacy),encoding='utf-8-sig')
        self.cfg=self.home/'config.json';self.cfg.write_text(json.dumps(cfg),encoding='utf-8')
        self.service=ModelService(self.db,self.cfg,self.workflow,self.home/'runs')
        self.ctx=SimpleNamespace(check=lambda:None,progress=lambda *args:None,id='fixture')
    def row(self,code='R4',name='checkpoints/krea/krea.safetensors',size=10,mtime='2026-09-20T00:00:00Z'):
        return dict(CurrentPath=str(self.roots[code]/name),RelativePath=name,FileName=name.split('/')[-1],SizeBytes=str(size),ModifiedTimestampUtc=mtime,StorageCode=code)
    def add(self,code,row=None,sha=None,full=False,registry=None,archives=None):
        row=row or self.row(code);hashes={row['CurrentPath']:dict(SHA256=sha,FileSize=row['SizeBytes'],ModifiedTimestampUtc=row['ModifiedTimestampUtc'])} if sha else {}
        result=self.repo.import_rows(code,[row],hashes,registry or {},archives or {},full,lambda:None);self.repo.storage(code,'AVAILABLE',scanned=True);return result
    def reference(self,name='krea.safetensors'):
        return dict(reference_id=1,workflow_id='w1',workflow_name='Krea QA workflow',raw_filename=name,type='Checkpoint')
    def test_identity_duplicates_different_names_and_different_hashes(self):
        self.add('R4',sha='a'*64);self.add('GD',self.row('GD','checkpoints/krea/renamed.safetensors'),sha='a'*64)
        self.assertEqual(self.repo.overview()['total_models'],1);self.assertEqual(self.repo.overview()['duplicate_groups'],1)
        self.add('SB',sha='b'*64);rows=self.repo.locations();self.assertEqual(len({r['model_id'] for r in rows}),2)
        m=match(self.reference(),rows,[],{'R4':'AVAILABLE','SB':'AVAILABLE','GD':'AVAILABLE'});self.assertEqual(m['status'],'MULTIPLE')
    def test_offline_cache_and_missing_are_distinct(self):
        self.add('SB');self.repo.storage('SB','OFFLINE');self.refs.append(self.reference());self.service.reconcile()
        self.assertEqual(len(self.repo.locations()),1);m=self.service.workflow_models('w1')[0];self.assertEqual(m['status'],'STORAGE_OFFLINE');self.assertEqual(m['storages']['SB'],'STORAGE_OFFLINE')
        self.repo.import_rows('SB',[],{},{},{},False,lambda:None);self.assertEqual(self.repo.locations()[0]['status'],'MISSING')
    def test_hash_invalidation_manual_metadata_and_alias(self):
        row=self.row();self.add('R4',row,sha='a'*64);old=self.repo.locations()[0]
        self.repo.edit(old['id'],dict(family='manual-family',aliases=['old_name.safetensors'],notes='note'))
        self.add('R4',row);new=self.repo.locations()[0];self.assertEqual(new['sha256'],'a'*64);self.assertEqual(new['family'],'manual-family')
        m=match(self.reference('old_name.safetensors'),[new],self.repo.aliases(),{'R4':'AVAILABLE'});self.assertEqual(m['match_type'],'manual_alias')
        row=self.row(size=11);self.add('R4',row);self.assertIsNone(self.repo.locations()[0]['sha256'])
    def test_last_used_not_model_mtime_and_search_privacy(self):
        row=self.row();self.add('R4',row);self.assertIsNone(self.repo.locations()[0]['last_used'])
        legacy={row['CurrentPath']:{'LastReferencedInWorkflow':'2026-09-01T00:00:00Z'}};self.add('R4',row,full=True,registry=legacy)
        d=self.repo.locations()[0];self.assertNotEqual(d['last_used'],d['mtime']);self.assertEqual(d['last_used_source'],'WORKFLOW_REFERENCE')
        self.refs.append(self.reference());self.service.reconcile();r=self.repo.search(Query('Krea QA',{},25,0));self.assertEqual(len(r['items']),1);self.assertNotIn('full_path',json.dumps(r));self.assertNotIn(str(self.home),json.dumps(r))
    def test_transaction_cancel_keeps_previous_record(self):
        row=self.row();self.add('R4',row);old=self.repo.locations()[0]
        def stop():raise JobCancelled('fixture')
        with self.assertRaises(JobCancelled):self.repo.import_rows('R4',[self.row(size=99)],{},{},{},False,stop)
        self.assertEqual(self.repo.locations()[0]['size'],old['size'])
    def test_existing_powershell_full_quick_and_cli_report_compatibility(self):
        # Real existing scanner on tiny temporary files, with an isolated workflow folder.
        for code,name in [('R4','checkpoints/krea/one.safetensors'),('SB','checkpoints/krea/two.safetensors'),('GD','checkpoints/krea/one.safetensors')]:
            p=self.roots[code]/name;p.parent.mkdir(parents=True);p.write_bytes(b'fixture same model')
        (self.workflows/'usage.json').write_text('{"note":"one.safetensors"}\n{"note":"ONE.SAFETENSORS one.safetensors"}')
        first=self.service.run(self.ctx,{'mode':'quick'});self.assertEqual(first['counts']['R4']['new'],1);self.assertEqual(self.repo.overview()['hash_known'],0)
        full=self.service.run(self.ctx,{'mode':'full'});self.assertEqual(full['status'],'SUCCEEDED');self.assertEqual(self.repo.overview()['duplicate_groups'],1);self.assertEqual(self.repo.overview()['hash_known'],2)
        self.assertIsNone(next(r for r in self.repo.locations() if r['storage_code']=='GD')['sha256'])
        self.assertEqual(self.repo.overview()['archive_candidates'],1)
        usage_path=next((self.home/'runs'/full['run_id']/'data').glob('model_usage.csv'))
        with usage_path.open(encoding='utf-8-sig') as stream:usage=list(csv.DictReader(stream))
        self.assertEqual(next(r for r in usage if r['CurrentPath'].endswith('one.safetensors'))['WorkflowReferenceCount'],'2')
        self.assertTrue(any(p.name=='model_registry.csv' for p in (self.home/'runs').rglob('*.csv')))
        quick=self.service.run(self.ctx,{'mode':'quick'});self.assertEqual(quick['counts']['R4']['unchanged'],1);self.assertEqual(self.repo.overview()['hash_known'],2)
        self.assertEqual((self.roots['R4']/'checkpoints/krea/one.safetensors').read_bytes(),b'fixture same model')
        legacy_root=Path(self.service.config()['maintenance_root'])
        tools.run(['cmd.exe','/c',str(legacy_root/'run_model_maintenance.bat')],timeout=20,cwd=str(legacy_root))
        self.assertTrue((legacy_root/'data/model_registry.csv').is_file())
        # A newer manual CLI flag wins over the Workbench's older copied reports.
        registry_path=legacy_root/'data/model_registry.csv'
        with registry_path.open(encoding='utf-8-sig',newline='') as stream:registry_rows=list(csv.DictReader(stream))
        for row in registry_rows:row['Pinned']='true'
        with registry_path.open('w',encoding='utf-8-sig',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=list(registry_rows[0]));writer.writeheader();writer.writerows(registry_rows)
        rerun=self.service.run(self.ctx,{'mode':'full'})
        self.assertEqual(self.repo.overview()['archive_candidates'],0)
        self.assertNotIn('HASH candidate:',(self.home/'runs'/rerun['run_id']/'stdout.log').read_text(encoding='utf-8'))
        one_storage=self.service.run(self.ctx,{'mode':'quick','targets':['R4']})
        self.assertEqual(one_storage['status'],'SUCCEEDED');self.assertEqual(one_storage['counts']['R4']['scanned'],1)
        self.roots['SB'].rename(self.home/'SB-offline');offline=self.service.run(self.ctx,{'mode':'quick'})
        self.assertEqual(offline['status'],'PARTIAL');self.assertEqual(next(r for r in self.repo.locations() if r['storage_code']=='SB')['status'],'PRESENT')

if __name__=='__main__':unittest.main()
