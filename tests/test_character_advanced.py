import base64,copy,io,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from data_fixture import migrate,PROJECT
sys.path.insert(0,str(PROJECT))
from PIL import Image
import character_manager as cm
import prompt_library as lib
from backend.services.database import DatabaseFactory
from backend.services.assets import AssetService
from backend.services.storage import Storage
from backend.services.search import Query
from features.character_manager.advanced import Service
from features.character_manager.relations import Relations


class FakeRelations:
    def history(self,cid,offset=0):return {f:dict(items=[],counts={'RETRY':1} if f=='generation_qa' else {'REVIEW':1},next_offset=None) for f in ('generation_qa','quality_gate')}
    def method(self,m):return dict(id=m['id'],name=m['name'],availability='NOT_CONFIGURED',models=[],workflow=None)
    def snapshot(self,feature,ident):return dict(id=ident,status='READY') if ident=='known' else None
    def caption(self,ident):return self.saved_caption
    def record(self,feature,ident):return self.saved_qa


class CharacterAdvancedTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.db=DatabaseFactory(self.root/'test.db');migrate(self.db.path)
        for module,key,value in [(cm,'DB',self.db.path),(cm,'ASSETS',self.root/'chars'),(lib,'DB',self.db.path),(lib,'ASSETS',self.root/'prompts'),(lib,'DATA',self.root)]:
            p=patch.object(module,key,value);p.start();self.addCleanup(p.stop)
        cm.init();lib.init();self.c=cm.save_character(dict(name='Advanced fixture',tags=['sample']))
        self.cid=self.c['id'];self.assets=AssetService(self.db,Storage(dict(characters=cm.ASSETS,prompt_assets=lib.ASSETS,temp=self.root/'staging')))
        self.relations=FakeRelations();self.s=Service(self.db,self.assets,self.relations)
        out=io.BytesIO();Image.new('RGB',(16,16),'red').save(out,format='PNG');self.raw=out.getvalue()
        cm.attribute(dict(character_id=self.cid,category='HAIR',name='Hair Color',value='blonde',lock_state='LOCK',source='USER_DEFINED'))
        cm.attribute(dict(character_id=self.cid,category='CLOTHING',name='Clothing',value='white dress',lock_state='VARIABLE',source='USER_DEFINED'))
    def add(self,kind='ORIGINAL',angle='FRONT',frame='FACE'):
        c=cm.add_reference(dict(character_id=self.cid,filename='fixture.png',data=base64.b64encode(self.raw).decode(),type=kind,view_angle=angle,framing=frame))
        return c['references'][-1]['id']
    def edit(self,rid,**metadata):
        c=self.s.get(self.cid);r=next(r for r in c['references'] if r['id']==rid)
        return self.s.save_reference(dict(character_id=self.cid,reference_id=rid,version=r['advanced']['version'],metadata=metadata))
    def test_existing_preservation_and_asset_cached_identity(self):
        rid=self.add();before=cm.all_for(self.cid)
        with patch.object(self.assets,'read_bytes',side_effect=AssertionError('No image reads')):
            c=self.s.get(self.cid)
        self.assertTrue(c['references'][0]['asset_id']);self.assertEqual(cm.all_for(self.cid),before)
        self.assertEqual(c['advanced_summary']['profile']['HAIR'],'Defined');self.assertEqual(c['advanced_summary']['profile']['EYES'],'Missing')
        c=self.edit(rid,style='anime',quality_status='PASS');self.assertEqual(cm.all_for(self.cid),before)
        self.assertEqual(self.assets.read_bytes(c['references'][0]['asset_id']),self.raw)
    def test_coverage_presets_sheet_views_and_missing(self):
        rid=self.add('CHARACTER_SHEET',frame='OTHER')
        c=self.edit(rid,included_views=['RIGHT_PROFILE'],sheet_slots=['face_right_profile','full_body'],quality_status='PASS')
        general=c['advanced_summary']['coverage']['general'];lora=c['advanced_summary']['coverage']['lora']
        self.assertNotEqual(len(general['missing']),len(lora['missing']))
        cell=next(s for s in general['slots'] if s['id']=='face_right_profile');self.assertEqual(cell['status'],'CHARACTER_SHEET');self.assertEqual(cell['count'],1)
        self.assertEqual(next(s for s in general['slots'] if s['id']=='face_front')['status'],'MISSING')
    def test_synthetic_selection_requires_opt_in_and_never_equal_original(self):
        original=self.add();rid=self.add('SYNTHETIC',angle='LEFT_45')
        c=self.edit(rid,quality_status='PASS',include_lora=True,parent_reference_ids=[original])
        self.assertEqual(c['advanced_summary']['selected_ids']['lora'],[])
        c=self.edit(rid,include_synthetic=True)
        self.assertIn(rid,c['advanced_summary']['selected_ids']['lora'])
        slot=next(s for s in c['advanced_summary']['readiness']['lora']['slots'] if s['id']=='face_left_45');self.assertEqual(slot['readiness'],'LOW');self.assertEqual(slot['status'],'SYNTHETIC')
        c=self.edit(rid,quality_status='REJECT');self.assertNotIn(rid,c['advanced_summary']['selected_ids']['lora'])
    def test_lineage_cycle_cross_character_and_version_conflict(self):
        a=self.add();b=self.add('SYNTHETIC');self.edit(b,parent_reference_ids=[a])
        with self.assertRaises(ValueError):self.edit(a,parent_reference_ids=[b])
        with self.assertRaises(ValueError):self.edit(a,parent_reference_ids=['missing'])
        with self.assertRaises(ValueError):self.s.save_reference(dict(character_id=self.cid,reference_id=b,version=0,metadata={}))
    def test_prepare_prompt_lock_variable_and_preferred(self):
        rid=self.add();self.s.save_preferences(dict(character_id=self.cid,version=0,preferred_references={'face_identity':rid}))
        p=self.s.prepare(dict(character_id=self.cid,preset='general',slot_id='face_right_profile',target='flux'))
        self.assertIn('blonde',p['prompt']);self.assertIn('RIGHT_PROFILE',p['prompt']);self.assertEqual(p['reference_id'],rid)
        p=self.s.prompt(dict(character_id=self.cid,target='pony',clothing='black dress',scene='forest'))
        self.assertIn('black dress',p['prompt']);self.assertNotIn('white dress',p['prompt']);self.assertIn('blonde',p['prompt'])
        self.assertEqual(len(p['blocks']),11)
        cm.attribute(dict(character_id=self.cid,category='CLOTHING',name='Clothing',value='white dress',lock_state='LOCK',source='USER_DEFINED'))
        with self.assertRaises(ValueError):self.s.prompt(dict(character_id=self.cid,target='flux',clothing='black dress'))
    def test_expression_lock_is_protected(self):
        cm.attribute(dict(character_id=self.cid,category='FACE',name='Expression',value='neutral',lock_state='LOCK',source='USER_DEFINED'))
        with self.assertRaises(ValueError):self.s.prompt(dict(character_id=self.cid,expression='smile'))
    def test_prompt_save_snapshot_without_image_copy(self):
        rid=self.add();before=self.s.get(self.cid)
        with patch.object(self.assets,'read_bytes',side_effect=AssertionError('No image read')):
            saved=self.s.save_prompt(dict(character_id=self.cid,reference_id=rid,target='flux',scene='forest',method='Prompt Only'))
        m=saved['metadata'];self.assertEqual(m['profile_snapshot']['attributes'],before['attributes']);self.assertEqual(m['reference_ids'],[rid]);self.assertEqual(m['method_snapshot']['name'],'Prompt Only')
        with self.assertRaises(ValueError):self.s.save_prompt(dict(character_id=self.cid,prompt='forgot locks'))
    def test_dataset_distribution_and_search_filters(self):
        self.add();self.add('SYNTHETIC',angle='LEFT_PROFILE',frame='FULL_BODY')
        c=self.s.get(self.cid);self.assertEqual(c['advanced_summary']['distribution']['view_angle']['FRONT'],1)
        self.assertEqual(len(self.s.search(Query('blonde',{'has_synthetic':True},10,0))['items']),1)
        self.assertEqual(self.s.search(Query('',{'lora_ready':True},10,0))['items'],[])
        self.assertEqual(len(self.s.search(Query('',{'has_qa_retry':True,'has_gate_review':True},10,0))['items']),1)
    def test_cached_caption_relation_and_explicit_import(self):
        rid=self.add();asset=self.s.get(self.cid)['references'][0]['asset_id']
        self.relations.saved_caption=dict(source_asset_id=asset,outputs={'generic':'caption fixture'},tags=['sample'])
        c=self.edit(rid,multi_caption_id='caption-run');r=c['references'][0]
        self.assertEqual(r['advanced']['caption'],'')
        c=self.s.import_caption(dict(character_id=self.cid,reference_id=rid,version=r['advanced']['version']))
        self.assertEqual(c['references'][0]['advanced']['caption'],'caption fixture')
        self.relations.saved_qa=dict(source_asset_id=asset,context={'character':{'id':self.cid}})
        self.edit(rid,qa_id='qa',gate_id='gate')
        self.relations.saved_qa['context']['character']['id']='wrong'
        with self.assertRaises(ValueError):self.edit(rid,qa_id='qa')
    def test_method_cached_availability_offline_and_no_ranking(self):
        r=Relations({});m=dict(id='m',name='InstantID',properties={},workflow='w',required_models=['model'],notes='')
        r.snapshot=lambda feature,ident:dict(id=ident,status='READY') if feature=='workflow_library' else dict(id=ident,status='PRESENT',availability='ONLINE')
        self.assertEqual(r.method(m)['availability'],'READY')
        r.snapshot=lambda feature,ident:dict(id=ident,status='READY') if feature=='workflow_library' else dict(id=ident,status='PRESENT',availability='OFFLINE')
        self.assertEqual(r.method(m)['availability'],'UNKNOWN')
        r.snapshot=lambda *args:None
        self.assertEqual(r.method(m)['availability'],'MISSING_WORKFLOW')
    def test_new_type_and_top_bottom_no_asset_copy(self):
        rid=self.add('DATASET',angle='TOP');before=self.s.get(self.cid)['references'][0]['asset_id']
        cm.update_reference(dict(character_id=self.cid,id=rid,type='OTHER',view_angle='BOTTOM'))
        self.assertEqual(self.s.get(self.cid)['references'][0]['asset_id'],before)

if __name__=='__main__':unittest.main()
