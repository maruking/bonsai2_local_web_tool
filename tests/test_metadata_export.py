import json,sys,tempfile,unittest,uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from data_fixture import migrate,PROJECT
sys.path.insert(0,str(PROJECT))
from backend.services.database import DatabaseFactory
from backend.services.assets import AssetService
from backend.services.storage import Storage
from backend.services.job_context import JobCancelled
from backend.services.search import Query
from features.metadata_export.service import Service
from features.metadata_export.collector import Collector
from features.metadata_export.formatting import safe_stem

class Context:
    def __init__(self,cancel_at=None):self.id=uuid.uuid4().hex;self.calls=0;self.cancel_at=cancel_at;self.messages=[]
    def check(self):
        self.calls+=1
        if self.cancel_at and self.calls>=self.cancel_at:raise JobCancelled('fixture cancellation')
    def progress(self,value,message):self.messages.append((value,message))

class ExportTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);root=Path(tmp.name);self.root=root;self.db=DatabaseFactory(root/'db.sqlite');migrate(self.db.path)
        self.assets=AssetService(self.db,Storage(dict(project_data=root/'data',temp=root/'temp')))
        self.ids=[self.assets.store_asset(b'fixture-'+bytes([i]),'project_data','.png',relative_path=f'{i}/same.png',source='test')['id'] for i in range(5)]
        self.service=Service(self.db,self.assets,{},root/'exports')
        self.refs={ident:dict(type='ORIGINAL',advanced=dict(include_lora=True,quality_status='PASS',include_synthetic=False,parent_reference_ids=[])) for ident in self.ids}
        self.refs[self.ids[1]]['advanced']['include_lora']=False
        self.refs[self.ids[2]]['advanced']['quality_status']='REJECT'
        self.refs[self.ids[3]].update(type='SYNTHETIC',advanced=dict(include_lora=True,quality_status='PASS',include_synthetic=True,parent_reference_ids=[]))
        def collect(ident,fields,at):
            a=self.assets.get_metadata(ident);doc=dict(schema='maru.metadata',schema_version='1.0',exported_at=at,source=dict(asset_id=ident,filename='same.png',known_sha256=a['sha256']))
            doc.update({x:None for x in ('prompt','tags','character','clothing','workflow','model','caption','qa','quality_gate','composition','color','background_remove')})
            doc['caption']=dict(data=dict(outputs=dict(recommended_caption='caption '+ident[:4],recommended_prompt='prompt')),
                                provenance=dict(source_feature='multi_caption',record_id='caption',record_version=1,snapshot_time=at,state='SAVED'))
            doc['tags']=dict(data=['red','dress'],provenance=dict(source_feature='character_manager',record_id='reference',record_version=1,snapshot_time=at,state='SAVED'))
            return doc,[],self.refs[ident]
        self.service.collector.collect=collect
    def body(self,ids=None,**kw):return dict(asset_ids=ids or self.ids,preset=kw.get('preset','GENERAL_ARCHIVE'),formats=kw.get('formats',['JSON','JSONL','TXT','CSV']),fields=kw.get('fields',['caption','tags']),options=kw.get('options',dict(collision='RENAME',txt_mode='CAPTION',include_synthetic=False)))
    def test_preview_and_dry_run_write_nothing(self):
        p=self.service.preview(self.body());self.assertEqual(p['counts']['selected'],5);self.assertEqual(p['counts']['json_files'],5);self.assertEqual(p['counts']['txt_files'],5);self.assertEqual(p['counts']['manifest_files'],3);self.assertFalse(self.service.output_root.exists())
    def test_four_formats_and_snapshot_manifest(self):
        b=self.body();ctx=Context();p=self.service.prepare_job(b);result=self.service.run(ctx,p);folder=Path(result['output_dir'])
        self.assertEqual(result['status'],'SUCCESS');self.assertEqual(result['counts']['completed'],5)
        self.assertEqual(len(list(folder.glob('*.json'))),6);self.assertEqual(len(list(folder.glob('*.txt'))),5)
        self.assertEqual(len((folder/'manifest.jsonl').read_text(encoding='utf-8').splitlines()),5)
        self.assertEqual(len((folder/'manifest.csv').read_text(encoding='utf-8').splitlines()),6)
        self.assertEqual(len((folder/'snapshot.jsonl').read_text(encoding='utf-8').splitlines()),5)
        manifest=json.loads((folder/'export_manifest.json').read_text(encoding='utf-8'));self.assertEqual(manifest['schema_version'],'1.0');self.assertEqual(manifest['asset_count'],5)
        self.assertEqual(self.service.detail(result['export_id'])['status'],'SUCCESS');self.assertTrue(ctx.messages)
        self.assertTrue(all(self.assets.get_metadata(i)['status']=='ready' for i in self.ids))
    def test_training_policy_and_synthetic_opt_in(self):
        p=self.service.preview(self.body(preset='TRAINING_DATASET'));self.assertEqual(p['counts']['eligible'],2);self.assertEqual(p['counts']['skipped'],3)
        p=self.service.preview(self.body(preset='TRAINING_DATASET',options=dict(collision='RENAME',txt_mode='CAPTION',include_synthetic=True)));self.assertEqual(p['counts']['eligible'],3)
    def test_collision_policy_and_filename_safety(self):
        self.assertEqual(safe_stem('../CON.png'),'asset_CON');self.assertEqual(safe_stem('bad<name>.png'),'bad_name_')
        p=self.service.preview(self.body(formats=['JSON']));self.assertEqual(p['counts']['json_files'],5)
        r=self.service.run(Context(),self.service.prepare_job(self.body(formats=['JSON'])));self.assertTrue((Path(r['output_dir'])/'same_005.json').exists())
        p=self.service.preview(self.body(formats=['JSON'],options=dict(collision='SKIP',txt_mode='CAPTION',include_synthetic=False)));self.assertEqual(p['counts']['json_files'],1)
    def test_missing_caption_omits_empty_txt(self):
        original=self.service.collector.collect
        def without_caption(ident,*args):
            doc,warnings,ref=original(ident,*args);doc['caption']=None;return doc,warnings,ref
        self.service.collector.collect=without_caption
        p=self.service.preview(self.body(ids=[self.ids[0]],formats=['JSON','TXT']));self.assertEqual(p['counts']['txt_files'],0);self.assertEqual(p['counts']['skipped_files'],1)
        r=self.service.run(Context(),self.service.prepare_job(self.body(ids=[self.ids[0]],formats=['JSON','TXT'])));self.assertEqual(r['status'],'PARTIAL');self.assertFalse(list(Path(r['output_dir']).glob('*.txt')))
    def test_partial_failure_keeps_successes(self):
        original=self.service.collector.collect
        def fail(ident,*args):
            if ident==self.ids[2]:raise ValueError('fixture failure')
            return original(ident,*args)
        self.service.collector.collect=fail
        r=self.service.run(Context(),self.service.prepare_job(self.body(formats=['JSONL'])));self.assertEqual(r['status'],'PARTIAL');self.assertEqual(r['counts']['completed'],4);self.assertEqual(r['counts']['failed'],1)
        folder=Path(r['output_dir']);self.assertEqual(len((folder/'manifest.jsonl').read_text(encoding='utf-8').splitlines()),4);self.assertEqual(json.loads((folder/'export_manifest.json').read_text(encoding='utf-8'))['status'],'PARTIAL')
    def test_cancel_keeps_written_files_and_manifest(self):
        ctx=Context(cancel_at=3);prepared=self.service.prepare_job(self.body(formats=['JSON','JSONL']))
        with self.assertRaises(JobCancelled):self.service.run(ctx,prepared)
        folder=Path(prepared['output_dir']);manifest=json.loads((folder/'export_manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['status'],'CANCELLED');self.assertEqual(manifest['asset_count'],2);self.assertEqual(self.service.detail(prepared['id'])['status'],'CANCELLED');self.assertTrue((folder/'same.json').exists())
    def test_collector_source_uses_cached_sha_and_parent(self):
        collector=Collector(self.assets,{})
        doc,warnings,ref=collector.collect(self.ids[0],[], '2026-09-27T00:00:00Z')
        self.assertEqual(doc['source']['known_sha256'],self.assets.get_metadata(self.ids[0])['sha256']);self.assertEqual(doc['source']['storage']['relative_path'],'0/same.png');self.assertIsNone(ref);self.assertFalse(warnings)
    def test_history_search_uses_character_and_output_names(self):
        original=self.service.collector.collect
        def named(ident,*args):
            doc,warnings,ref=original(ident,*args);doc['character']=dict(data=dict(name='Princess Fixture'));return doc,warnings,ref
        self.service.collector.collect=named
        record=self.service.run(Context(),self.service.prepare_job(self.body(ids=[self.ids[0]],formats=['JSON'],fields=['character'])))
        self.assertEqual(len(self.service.repository.search(Query(text='Princess Fixture'))['items']),1)
        self.assertEqual(len(self.service.repository.search(Query(text='same.json'))['items']),1)
    def test_public_relation_snapshots_and_provenance(self):
        collector=Collector(self.assets,{})
        records={
            ('multi_caption','for_asset'):dict(id='caption1',version=3,outputs=dict(recommended_caption='saved caption'),tags=['tag'],engines=[dict(engine='wd14',raw=dict(tags=['tag']))],saved=[]),
            ('generation_qa','for_asset'):dict(latest=dict(id='qa1',version=2,context=dict(character=dict(id='character1',name='Saved Character'),prompt=dict(id='prompt1'),workflow=dict(id='workflow1'),model=dict(id='model1')),decision='REVIEW',issues=[]),ids=['qa1']),
            ('quality_gate','for_qa_ids'):dict(id='gate1',version=1,decision='REVIEW',package=dict(negative='saved')),
            ('clothing_analyzer','for_asset'):dict(id='clothing1',version=1,items=[dict(category='DRESS',material='lace')]),
            ('composition_crop','for_asset'):dict(id='crop1',version=1,plan=dict(normalized_bounds=dict(x=0,y=0,width=1,height=1))),
            ('color_recolor','for_asset'):dict(id='color1',version=1,palette=[dict(hex='#ffffff')]),
            ('advanced_background_remove','for_asset'):dict(id='bg1',version=1,recommendation=dict(recommended='EXISTING_BG_REMOVE'),results=[dict(backend_kind='EXISTING_BG_REMOVE',review_status='PASS',preferred=True)]),
            ('workflow_library','snapshot'):dict(id='workflow1',name='cached workflow',sha256='known'),
            ('model_registry','snapshot'):dict(id='model1',filename='cached.safetensors',sha256='known'),
        }
        collector.owner=lambda name,method,*args:records.get((name,method))
        with patch('features.metadata_export.collector.prompts.get_prompt',return_value=dict(id='prompt1',version=4,prompt='saved prompt',negative_prompt='saved negative',tags=['tag'])):
            doc,warnings,_=collector.collect(self.ids[0],['prompt','tags','character','clothing','workflow','model','caption','qa','quality_gate','composition','color','background_remove'],'2026-09-27T00:00:00Z')
        self.assertEqual(doc['prompt']['data']['prompt'],'saved prompt');self.assertEqual(doc['workflow']['data']['sha256'],'known')
        self.assertEqual(doc['model']['data']['filename'],'cached.safetensors');self.assertEqual(doc['character']['data']['name'],'Saved Character')
        self.assertEqual(doc['quality_gate']['data']['decision'],'REVIEW');self.assertEqual(doc['background_remove']['data']['results'][0]['review_status'],'PASS')
        self.assertEqual(doc['caption']['provenance']['record_version'],3);self.assertFalse(warnings)

if __name__=='__main__':unittest.main(verbosity=2)
