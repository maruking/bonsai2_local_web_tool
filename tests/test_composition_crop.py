import base64,copy,io,json,sys,tempfile,time,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from data_fixture import migrate,PROJECT
sys.path.insert(0,str(PROJECT))
from PIL import Image,ImageDraw
import character_manager as cm
import prompt_library as lib
import image_tools as images
from backend.services.database import DatabaseFactory
from backend.services.assets import AssetService
from backend.services.storage import Storage
from backend.services.search import Query
from backend.services.jobs import JobService
from backend.services.runtime import Manager
from backend.services.gpu_resources import ResourceManager
from features.character_manager.advanced import Service as CharacterService
from features.composition_crop.service import Service
from features.composition_crop.relations import Relations
from features.composition_crop import geometry,candidates
from features.image_tools.crop_plan import CropPlans

class CompositionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.db=DatabaseFactory(self.root/'test.db');migrate(self.db.path)
        for module,key,value in [(cm,'DB',self.db.path),(cm,'ASSETS',self.root/'chars'),(lib,'DB',self.db.path),(lib,'ASSETS',self.root/'prompts'),(lib,'DATA',self.root)]:
            p=patch.object(module,key,value);p.start();self.addCleanup(p.stop)
        cm.init();lib.init();self.c=cm.save_character(dict(name='Crop fixture'))
        self.assets=AssetService(self.db,Storage(dict(project_data=self.root/'data',characters=cm.ASSETS,prompt_assets=lib.ASSETS,temp=self.root/'staging')))
        self.character=CharacterService(self.db,self.assets,SimpleNamespace(method=lambda m:m,history=lambda cid:{}))
        self.relations=Relations({'character_manager':self.character},self.assets)
        self.faces=[dict(normalized_bbox=[.45,.15,.1,.1],source='FIXTURE')]
        self.relations.measure=lambda raw,policy:dict(faces=self.faces,face_detection='FIXTURE')
        self.s=Service(self.db,self.assets,self.relations,lambda *args:dict(output='{}'),'fixture')
        im=Image.new('RGBA',(300,400),(0,0,0,0));ImageDraw.Draw(im).rectangle((100,40,199,359),fill='white');out=io.BytesIO();im.save(out,format='PNG');self.raw=out.getvalue()
        self.source=self.s.upload(dict(name='crop-fixture.png',data=base64.b64encode(self.raw).decode()))
    def analyze(self,**kw):return self.s.analyze(dict(source_asset_id=self.source['id'],target_ratio='9:16',intent='PORTRAIT',**kw))
    def save(self,r,**kw):return self.s.save(dict(id=r['id'],version=r['version'],candidate_id=r['candidates'][0]['crop_id'],notes='saved fixture',**kw))
    def test_upload_cpu_metrics_and_no_face(self):
        self.faces=[]
        for fmt in ('PNG','JPEG','WEBP'):
            out=io.BytesIO();Image.new('RGB',(100,80),'white').save(out,format=fmt);a=self.s.upload(dict(name='fixture.'+fmt.lower(),data=base64.b64encode(out.getvalue()).decode()))
            r=self.s.analyze(dict(source_asset_id=a['id'],target_ratio='1:1'));self.assertEqual(r['metrics']['width'],100);self.assertEqual(r['metrics']['face_count'],0);self.assertTrue(r['candidates'])
        r=self.analyze();self.assertEqual(r['metrics']['subject_basis'],'ALPHA_FOREGROUND');self.assertGreater(r['metrics']['foreground_occupancy'],0)
    def test_face_safe_and_ratios(self):
        r=self.analyze();face=next(c for c in r['candidates'] if c['kind']=='FACE_SAFE');self.assertEqual(face['face_coverage'],1);self.assertGreaterEqual(face['headroom'],.039)
        for target in ('1:1','4:3','3:2','16:9','9:16','7:11'):
            out=candidates.generate(r['metrics'],r['context'],target,[720,1280],'CUSTOM')
            for c in out:
                p=c['pixel_bounds'];n=c['normalized_bounds'];self.assertLessEqual(abs(p['width']-p['height']*geometry.ratio(target)),1);self.assertLessEqual(n['x']+n['width'],1.000001);self.assertLessEqual(n['y']+n['height'],1.000001)
    def test_multiple_faces_unfit_are_not_marked_safe(self):
        self.faces=[dict(normalized_bbox=[.01,.2,.15,.15]),dict(normalized_bbox=[.84,.2,.15,.15])]
        r=self.analyze();self.assertFalse(any(c['kind']=='FACE_SAFE' for c in r['candidates']));self.assertTrue(any(i['code']=='MULTI_SUBJECT_RISK' for c in r['candidates'] for i in c['risk_flags']))
    def test_full_body_reference_and_conservative_unknown(self):
        c=cm.add_reference(dict(character_id=self.c['id'],filename='body.png',data=base64.b64encode(self.raw).decode(),type='ORIGINAL',view_angle='FRONT',framing='FULL_BODY'));rid=c['references'][0]['id'];before=cm.all_for(c['id'])
        r=self.s.analyze(dict(source_kind='reference',source_id=rid,character_id=c['id'],intent='FULL BODY',target_ratio='9:16'))
        self.assertEqual(r['candidates'][0]['kind'],'FULL_BODY_SAFE');self.assertEqual(r['context']['reference']['view_angle'],'FRONT');self.assertIn('main_reference_id',r['context']['character']);self.assertEqual(cm.all_for(c['id']),before)
        m=copy.deepcopy(r['metrics']);m['subject_basis']='EDGE_EXTENT_PROXY';self.assertFalse(any(c['kind']=='FULL_BODY_SAFE' for c in candidates.generate(m,r['context'],'9:16',[720,1280],'FULL BODY')))
    def test_clothing_and_qa_snapshots(self):
        clothing=dict(id='clothing',version=1,source_asset_id=self.source['id'],items=[dict(item_id='dress',name='long dress',category='DRESS',body_regions=['legs'])])
        qa=dict(id='qa',version=1,source_asset_id=self.source['id'],context={},issues=[dict(category='BODY',observation='framing'),dict(category='LIGHTING')])
        self.relations.clothing=lambda ident:clothing if ident else None;self.relations.qa=lambda ident:qa if ident else None
        r=self.s.analyze(dict(source_kind='clothing',source_id='clothing',qa_id='qa',target_ratio='16:9'))
        self.assertTrue(any(v['code']=='IMPORTANT_CLOTHING_CUT' for c in r['candidates'] for v in c['risk_flags']));self.assertEqual(len(r['context']['qa']['issues']),1)
        qa['version']=2;self.assertTrue(self.s.get(r['id'])['stale'])
    def test_adjust_clamp_ratio_minimum_upscale_and_reload(self):
        r=self.analyze();r=self.save(r,bounds=dict(x=5,y=-2,width=.3,height=.3),lock_ratio=True,target_resolution=[1080,1920]);p=r['plan'];self.assertEqual(p['source'],'USER_DEFINED');self.assertEqual(p['pixel_bounds']['top'],0);self.assertLessEqual(p['pixel_bounds']['right'],300);self.assertLessEqual(abs(p['pixel_bounds']['width']/p['pixel_bounds']['height']-9/16),.01);self.assertIn('UPSCALE_REQUIRED',[v['code'] for v in p['risk_flags']]);self.assertEqual(self.s.get(r['id'])['plan'],p)
        for value in (float('nan'),float('inf')):
            with self.assertRaises(ValueError):geometry.bounds(dict(x=value,y=0,width=.5,height=.5),300,400)
        with self.assertRaises(ValueError):geometry.bounds(dict(x=0,y=0,width=0,height=.5),300,400)
    def test_handoff_no_crop_until_explicit_execution(self):
        r=self.save(self.analyze());context=SimpleNamespace(public_services={'composition_crop':self.s},jobs=SimpleNamespace(assets=self.assets));legacy=SimpleNamespace(invoke=lambda name,*a:getattr(images,name)(*a));bridge=CropPlans(context,legacy)
        with self.db.connect() as con:count=con.execute('SELECT count(*) FROM assets').fetchone()[0]
        plan=bridge.get(r['id']);request=bridge.prepare(dict(plan_id=r['id'],version=r['version']));self.assertEqual(plan['normalized_bounds'],r['plan']['normalized_bounds'])
        with self.db.connect() as con:self.assertEqual(con.execute('SELECT count(*) FROM assets').fetchone()[0],count)
        ctx=SimpleNamespace(id='image-fixture',check=lambda:None,output=lambda *args:None)
        out=bridge.run(ctx,request);self.assertEqual(out['outputs'][0]['output_resolution'],[r['plan']['pixel_bounds']['width'],r['plan']['pixel_bounds']['height']]);self.assertEqual(self.assets.read_bytes(self.source['id']),self.raw);self.assertFalse(out['resize_executed'])
    def test_source_stale_blocks_handoff_no_rehash(self):
        r=self.save(self.analyze())
        with self.db.transaction() as con:con.execute('UPDATE assets SET sha256=? WHERE id=?',('cached-change',self.source['id']))
        with patch.object(self.assets,'read_bytes',side_effect=AssertionError('No hash read')):
            self.assertTrue(self.s.get(r['id'])['stale'])
            with self.assertRaises(ValueError):self.s.handoff(r['id'])
    def test_off_search_save_and_prompt_reference(self):
        prompt=lib.save(dict(title='Portrait fixture',type='Image',prompt='portrait',metadata=dict(source_asset_id=self.source['id'],framing='full body')))
        with patch.object(self.s,'vision_call',side_effect=AssertionError('Bonsai OFF')):
            r=self.s.analyze(dict(source_kind='prompt',source_id=prompt['id'],target_ratio='1:1'));r=self.save(r);self.assertEqual(r['context']['framing'],'FULL_BODY');self.assertEqual(len(self.s.repository.search(Query(text='saved fixture'))['items']),1);self.assertTrue(self.s.handoff(r['id']));self.assertEqual(lib.get(prompt['id'])['version'],prompt['version'])
    def test_vision_only_explains_existing_ids_and_keeps_plan(self):
        r=self.save(self.analyze());ctx=SimpleNamespace(id='review-fixture',check=lambda:None,progress=lambda *a:None);self.s.vision_call=lambda *a:dict(output=json.dumps(dict(preferred_candidate=r['candidates'][0]['crop_id'],reason='balanced',semantic_note='intentional space',pixel_bounds=dict(left=9999))))
        self.s.review(ctx,dict(run_id=r['id']));after=self.s.get(r['id']);self.assertEqual(after['plan'],r['plan']);self.assertNotIn('pixel_bounds',after['review']);self.assertEqual(after['review']['status'],'SUCCEEDED')
        self.s.vision_call=lambda *a:dict(output='{"preferred_candidate":"invented"}')
        with self.assertRaises(ValueError):self.s.review(ctx,dict(run_id=r['id']))
        self.assertEqual(self.s.get(r['id'])['plan'],r['plan'])
    def test_vision_job_runtime_lease_and_release(self):
        r=self.analyze();cfg=json.loads((PROJECT/'config/services/jobs.json').read_text());sample={'gpu':{'name':'Mock','total_mib':24000,'used_mib':1000,'free_mib':23000},'processes':[],'process_query_known':True};resources=ResourceManager(cfg,lambda:sample)
        manager=Manager(lambda:dict(model='fixture',idle_timeout_minutes=15,auto_unload=True),lambda:self.root/'projector',watch=False);manager.resources=resources;resources.runtime=manager
        jobs=JobService(self.db,resources,dict(cfg,heartbeat_seconds=.1),self.assets);self.addCleanup(jobs.stop)
        def vision(*args):
            with manager.lease(vision=True):
                self.assertEqual(manager.status()['lease_count'],1)
                return dict(output=json.dumps(dict(preferred_candidate=r['candidates'][0]['crop_id'],reason='fixture')))
        self.s.vision_call=vision;jobs.register('composition_crop','vision_review',self.s.review,prepare=self.s.prepare_review,describe=lambda b:dict(lane='gpu',runtime_id='bonsai',estimated_vram_mb=2048));jobs.start()
        with patch.object(manager,'_start',return_value={'startup':None}):
            j=jobs.submit('composition_crop','vision_review',dict(run_id=r['id']));end=time.monotonic()+8
            while time.monotonic()<end:
                j=jobs.get(j['id'])
                if j['status'] in ('succeeded','failed','cancelled'):break
                time.sleep(.02)
        self.assertEqual(j['status'],'succeeded',j.get('error'));self.assertEqual(manager.status()['lease_count'],0);self.assertFalse(resources.leases)
    def test_image_tools_existing_cpu_operations(self):
        im=Image.new('RGBA',(80,60),'red');before=im.tobytes()
        self.assertEqual(images.cpu(im,dict(operation='resize',width=40,height=20,aspect_lock=False)).size,(40,20))
        self.assertEqual(images.cpu(im,dict(operation='crop',crop=[.25,0,.5,1])).size,(40,60))
        self.assertEqual(images.cpu(im,dict(operation='convert')).tobytes(),before);self.assertEqual(im.tobytes(),before)
    def test_shared_qa_detector_adapter_uses_oriented_temporary_preview(self):
        from features.generation_qa.composition_public import measure_image
        im=Image.new('RGB',(80,40),'white');exif=Image.Exif();exif[274]=6;out=io.BytesIO();im.save(out,format='JPEG',exif=exif)
        visited=[]
        def faces(path):
            visited.append(path)
            with Image.open(path) as preview:self.assertEqual(preview.size,(40,80))
            return dict(faces=[],face_count=0,face_detection='FIXTURE')
        measured=measure_image(SimpleNamespace(backends=SimpleNamespace(faces=faces)),out.getvalue(),self.s.policy())
        self.assertEqual((measured['width'],measured['height']),(40,80));self.assertFalse(visited[0].exists())

if __name__=='__main__':unittest.main(verbosity=2)
