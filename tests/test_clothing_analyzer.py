import base64,copy,io,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from data_fixture import migrate,PROJECT
sys.path.insert(0,str(PROJECT))
from PIL import Image
import character_manager as cm
import prompt_library as lib
from backend.services.database import DatabaseFactory
from backend.services.assets import AssetService
from backend.services.storage import Storage
from backend.services.search import Query
from backend.services.job_context import JobCancelled
from features.character_manager.advanced import Service as CharacterService
from features.character_manager import clothing_public
from features.clothing_analyzer.service import Service
from features.clothing_analyzer.relations import Relations
from features.clothing_analyzer import schema

class ClothingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);root=Path(self.tmp.name)
        self.db=DatabaseFactory(root/'test.db');migrate(self.db.path)
        for module,key,value in [(cm,'DB',self.db.path),(cm,'ASSETS',root/'chars'),(lib,'DB',self.db.path),(lib,'ASSETS',root/'prompts'),(lib,'DATA',root)]:
            p=patch.object(module,key,value);p.start();self.addCleanup(p.stop)
        cm.init();lib.init();self.c=cm.save_character(dict(name='Clothing fixture'))
        cm.attribute(dict(character_id=self.c['id'],category='CLOTHING',name='Clothing',value='white dress',lock_state='VARIABLE',source='USER_DEFINED'))
        self.assets=AssetService(self.db,Storage(dict(project_data=root/'data',characters=cm.ASSETS,prompt_assets=lib.ASSETS,temp=root/'staging')))
        self.character=CharacterService(self.db,self.assets,SimpleNamespace(method=lambda m:m,history=lambda cid:{}))
        self.relations=Relations({'character_manager':self.character})
        self.relations.dialects=lambda:['pony','sdxl','flux','krea2','generic']
        self.s=Service(self.db,self.assets,self.relations,lambda *a:dict(output=json.dumps(self.proposal)),'fixture-model')
        out=io.BytesIO();Image.new('RGB',(24,32),'white').save(out,format='PNG');self.raw=out.getvalue()
        self.source=self.s.upload(dict(name='test.png',data=base64.b64encode(self.raw).decode()))
        self.proposal=dict(items=[dict(item_id='dress',category='DRESS',name='royal dress',color='white',secondary_color='gold',accent_color='pink',material='satin-like',pattern='solid',decoration=['embroidery'],body_regions=['torso','legs'],coverage=['waist','ankles'],condition='normal',layer_order=2),dict(item_id='shirt',category='INNER_TOP',name='shirt',color='blue',body_regions=['torso'])],layers=[dict(item_id='shirt',relation='under',related_item_id='dress')])
        self.ctx=SimpleNamespace(id='job-fixture',check=lambda:None,progress=lambda *a:None)
    def create(self,**kw): return self.s.create(dict(source_asset_id=self.source['id'],character_id=self.c['id'],**kw))
    def analyze(self):
        r=self.create();self.s.vision(self.ctx,self.s.prepare_vision(dict(run_id=r['id'])));r=self.s.get(r['id']);return self.s.accept(dict(id=r['id'],version=r['version']))
    def save(self,r,items=None,**kw):return self.s.save(dict(id=r['id'],version=r['version'],items=items if items is not None else r['items'],layers=r['layers'],notes=kw.get('notes','')))
    def test_upload_formats_and_immutable_reference(self):
        for fmt in ('PNG','JPEG','WEBP'):
            out=io.BytesIO();Image.new('RGB',(12,12)).save(out,format=fmt)
            a=self.s.upload(dict(name='fixture.'+fmt.lower(),data=base64.b64encode(out.getvalue()).decode()))
            self.assertEqual(self.assets.read_bytes(a['id']),out.getvalue())
        before=cm.all_for(self.c['id']);r=self.analyze();self.assertEqual(cm.all_for(self.c['id']),before);self.assertEqual(self.assets.read_bytes(r['source_asset_id']),self.raw)
    def test_vision_multiple_items_and_explicit_acceptance(self):
        r=self.create();self.s.vision(self.ctx,dict(run_id=r['id']));r=self.s.get(r['id']);self.assertEqual(r['items'],[]);self.assertEqual(len(r['proposals']['items']),2)
        r=self.s.accept(dict(id=r['id'],version=r['version']));self.assertEqual(r['layers'][0]['relation'],'under');self.assertEqual(r['items'][0]['material_basis'],'appearance-based estimate');self.assertIsNone(r['items'][0]['target_color'])
    def test_user_defined_survives_reanalysis_and_conflict(self):
        r=self.analyze();r['items'][0]['color']='black';r=self.save(r);version=r['version'];self.assertEqual(r['items'][0]['source'],'USER_DEFINED')
        self.s.vision(self.ctx,dict(run_id=r['id']));r=self.s.get(r['id']);r=self.s.accept(dict(id=r['id'],version=r['version']))
        self.assertEqual(next(i for i in r['items'] if i['item_id']=='dress')['color'],'black')
        with self.assertRaises(ValueError):self.s.save(dict(id=r['id'],version=version,items=r['items']))
    def test_character_reference_generated_and_clothing_state(self):
        c=cm.add_reference(dict(character_id=self.c['id'],filename='fixture.png',data=base64.b64encode(self.raw).decode(),type='GENERATED_RESULT',view_angle='FRONT',framing='FULL_BODY'));rid=c['references'][0]['id']
        r=self.s.create(dict(character_id=c['id'],reference_id=rid));self.assertEqual(r['reference_ids'],[rid]);r['items']=schema.items(self.proposal['items']);r=self.save(r)
        before=cm.all_for(c['id']);r=self.s.save_state(dict(id=r['id'],version=r['version'],name='white_dress'))
        states=clothing_public.states(self.character,c['id']);self.assertEqual(len(states),1);self.assertEqual(states[0]['items'],r['items']);self.assertEqual(cm.all_for(c['id']),before)
        context=self.s.context(dict(character_id=c['id'],state_id=states[0]['id']));self.assertEqual(context['state']['name'],'white_dress')
        self.character.save_preferences(dict(character_id=c['id'],version=0,preferred_references=dict(clothing=rid)))
        self.assertEqual(self.s.context(dict(character_id=c['id']))['character']['preferences']['preferred_references']['clothing'],rid)
        with self.db.transaction() as con:con.execute('UPDATE character_clothing_states SET name=? WHERE id=?',('revised fixture',states[0]['id']))
        self.assertIn('Clothing State snapshot changed',self.s.get(r['id'])['changes'])
    def test_variable_lock_preferred_and_relation_changes(self):
        r=self.analyze();self.assertEqual(self.s.get(r['id'])['warnings'],[])
        c=cm.all_for(self.c['id']);a=c['attributes'][0];cm.attribute(dict(a,character_id=c['id'],lock_state='LOCK'))
        now=self.s.get(r['id']);self.assertTrue(now['warnings']);self.assertTrue(now['stale']);self.assertEqual(now['character']['attributes'][0]['lock_state'],'VARIABLE')
        self.assertIn('Clothing LOCK',self.s.prompt(dict(id=r['id']))['warnings'][0])
    def test_dialects_prompt_library_and_off_cpu(self):
        r=self.analyze()
        with patch.object(self.s,'vision_call',side_effect=AssertionError('OFF')),patch.object(self.assets,'read_bytes',side_effect=AssertionError('No image read')):
            for target in ('pony','sdxl','flux','krea2','generic'):
                p=self.s.prompt(dict(id=r['id'],target=target));self.assertEqual(p['style'],'tags' if target in ('pony','sdxl') else 'natural');self.assertIn('royal dress',p['prompt'])
                self.assertIn('gold',p['prompt']);self.assertIn('shirt under royal dress',p['prompt'])
            p=self.s.prompt(dict(id=r['id'],style='structured'));self.assertIn('MATERIAL',json.loads(p['prompt']))
            saved=self.s.save_prompt(dict(id=r['id'],target='pony'));self.assertEqual(saved['metadata']['source_asset_id'],r['source_asset_id'])
            self.save(r,notes='search dress memo');self.assertEqual(len(self.s.repository.search(Query(text='satin-like'))['items']),1)
    def test_recolor_mask_text_only(self):
        r=self.analyze();r['items'][0]['target_color']='black';r=self.save(r)
        r=self.s.edit_preparation(dict(id=r['id'],version=r['version'],item_id='dress'));i=r['items'][0]
        self.assertIn('white to black',i['edit_instruction']);self.assertIn('shirt',i['preserve_instruction']);self.assertIn('ankles',i['mask_instruction']);self.assertIsNone(i['mask_asset_id']);self.assertIsNone(i['bbox']);self.assertEqual(i['segment_status'],'NOT_CONFIGURED')
    def test_qa_gate_relations_are_same_source_snapshots(self):
        r=self.analyze();qa=dict(id='qa',version=2,source_asset_id=r['source_asset_id'],issues=[dict(id='seam',category='CLOTHING',observation='odd seam')],context=dict(character=dict(locks=['white dress'])))
        gate=dict(id='gate',version=3,qa=qa,package=dict(avoid_candidates=['odd seams'],retry_conditions=['fix seam'],decision='REVIEW'))
        self.relations.record=lambda f,i:qa if f=='generation_qa' else gate
        source=self.s.create(dict(qa_id='qa'));self.assertEqual(source['source_asset_id'],r['source_asset_id'])
        for feature,ident,issue in [('generation_qa','qa','seam'),('quality_gate','gate',None)]:r=self.s.link(dict(id=r['id'],version=r['version'],item_id='dress',feature=feature,record_id=ident,issue_id=issue))
        self.assertEqual(r['relations'][1]['snapshot']['avoid'],['odd seams']);self.assertIn('locks',r['relations'][1]['snapshot']['character_lock'])
        qa['issues'][0]['category']='FACE'
        with self.assertRaises(ValueError):self.s.link(dict(id=r['id'],version=r['version'],item_id='dress',feature='generation_qa',record_id='qa',issue_id='seam'))
    def test_stale_cached_hash_without_rehash(self):
        r=self.create()
        with self.db.transaction() as con:con.execute('UPDATE assets SET sha256=? WHERE id=?',('cached-change',r['source_asset_id']))
        with patch.object(self.assets,'read_bytes',side_effect=AssertionError('No rehash')):self.assertIn('Source Asset cached hash changed',self.s.get(r['id'])['changes'])
    def test_validation_errors_and_cancellation_keep_items(self):
        r=self.analyze();original=copy.deepcopy(r['items'])
        self.s.vision_call=lambda *a:dict(output='not json')
        with self.assertRaises(ValueError):self.s.vision(self.ctx,dict(run_id=r['id']))
        self.assertEqual(self.s.get(r['id'])['ai_status'],'ERROR');self.assertEqual(self.s.get(r['id'])['items'],original)
        self.ctx.check=lambda:(_ for _ in ()).throw(JobCancelled('cancel'))
        with self.assertRaises(JobCancelled):self.s.vision(self.ctx,dict(run_id=r['id']))
        self.assertEqual(self.s.get(r['id'])['ai_status'],'CANCELLED')
        with self.assertRaises(ValueError):schema.items([dict(category='INVALID')])
        with self.assertRaises(ValueError):schema.items([dict(confidence=float('nan'))])
    def test_saved_caption_reuse_public_contract(self):
        from features.multi_caption.service import Service as CaptionService
        from features.multi_caption.repository import Repository
        caption=object.__new__(CaptionService);caption.repository=Repository(self.db)
        caption.repository.create('caption',dict(source_asset_id=self.source['id'],filename='fixture',engines=[]),self.source['id'])
        caption.repository.finish('caption','SUCCEEDED',{},dict(generic='white dress'))
        self.relations.services['multi_caption']=caption
        r=self.create();self.assertEqual(r['captions'][0]['outputs']['generic'],'white dress');self.assertEqual(r['items'],[])

if __name__=='__main__':unittest.main(verbosity=2)
