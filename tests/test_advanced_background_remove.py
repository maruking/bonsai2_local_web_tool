import base64,copy,io,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from data_fixture import migrate,PROJECT
sys.path.insert(0,str(PROJECT))
from PIL import Image,ImageDraw
from backend.services.database import DatabaseFactory
from backend.services.assets import AssetService
from backend.services.storage import Storage
from backend.services.search import Query
from features.advanced_background_remove.service import Service
from features.advanced_background_remove import discovery,characteristics,recommendation
from features.advanced_background_remove.quality import metrics
from features.image_tools import background_public

class FakeOwner:
    def __init__(self):self.models=[dict(id='u2netp',label='U2Netp',backend='u2netp-onnx',kind='background',ready=True,missing=[]),dict(id='birefnet-general',label='BiRefNet',backend='birefnet-onnx',kind='background',ready=False,missing=['not installed'])]
    def invoke(self,method,*args):return dict(models=self.models) if method=='registry' else None

class FakeRelations:
    def __init__(self):self.character_record=dict(id='character',name='fixture')
    def resolve(self,b):return b.get('source_id') or b.get('source_asset_id')
    def context(self,b,source):return dict(character=self.character_record if b.get('character_id') else None,clothing=None,crop=None,color=None,qa=None,gate=None,prompt=None,reference_ids=[])
    def character(self,ident):return self.character_record if ident=='character' else None

class BackgroundTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);root=Path(t.name);self.db=DatabaseFactory(root/'db.sqlite');migrate(self.db.path)
        self.assets=AssetService(self.db,Storage(dict(project_data=root/'data',temp=root/'staging')));self.owner=FakeOwner();self.relations=FakeRelations();self.s=Service(self.db,self.assets,self.relations,self.owner,background_public)
        im=Image.new('RGB',(100,100),'white');ImageDraw.Draw(im).rectangle((30,20,69,79),fill='red');self.source=self.upload(im)
        self.ctx=SimpleNamespace(id='a'*32,check=lambda:None,output=lambda *a:None,progress=lambda *a:None)
    def upload(self,im,fmt='PNG'):
        out=io.BytesIO();im.save(out,format=fmt)
        return self.s.upload(dict(name='fixture.'+fmt.lower(),data=base64.b64encode(out.getvalue()).decode()))
    def analyze(self,**kw):return self.s.analyze(dict(source_asset_id=self.source['id'],**kw))
    @staticmethod
    def fake_run(owner,model,source,result,mask):
        with Image.open(source) as raw:im=raw.convert('RGBA')
        alpha=Image.new('L',im.size,0);ImageDraw.Draw(alpha).rectangle((int(im.width*.28),int(im.height*.18),int(im.width*.72),int(im.height*.82)),fill=255)
        im.putalpha(alpha);im.save(result);alpha.save(mask);return dict(provider=['CPUExecutionProvider'],worker_exited=True)
    def test_upload_formats_discovery_and_recommendation(self):
        for fmt in ('PNG','JPEG','WEBP'):
            a=self.upload(Image.new('RGB',(10,10),'white'),fmt);self.assertEqual(self.s.source(a['id'])['id'],a['id'])
        states=self.s.backends();self.assertEqual(next(x for x in states if x['kind']=='EXISTING_BG_REMOVE')['status'],'AVAILABLE');self.assertEqual(next(x for x in states if x['kind']=='BIREFNET')['status'],'NOT_CONFIGURED');self.assertEqual(next(x for x in states if x['kind']=='SAM_BASED')['status'],'UNAVAILABLE');self.assertEqual(next(x for x in states if x['kind']=='MANUAL_ONLY')['status'],'AVAILABLE')
        r=self.analyze();self.assertTrue(r['characteristics']['plain_background_likely']);self.assertTrue(r['characteristics']['white_background_dominant']);self.assertEqual(r['recommendation']['recommended'],'EXISTING_BG_REMOVE')
    def test_alpha_inspect_and_hair_proxy(self):
        im=Image.new('RGBA',(40,40),(0,0,0,0));ImageDraw.Draw(im).rectangle((10,5,30,35),fill=(200,0,0,180));a=self.upload(im)
        r=self.s.analyze(dict(source_asset_id=a['id']));self.assertTrue(r['characteristics']['transparent_background_likely']);self.assertTrue(r['characteristics']['semi_transparent_pixels_likely']);self.assertEqual(r['recommendation']['recommended'],'INSPECT_ONLY')
        with self.assertRaises(ValueError):self.s.prepare_job(dict(run_id=r['id'],mode='recommended'))
        c=dict(r['characteristics'],alpha_already_present=False,transparent_background_likely=False,hair_like_fine_edge_likely=True)
        self.owner.models[1].update(ready=True,missing=[]);x=recommendation.recommend(c,self.s.backends());self.assertEqual(x['recommended'],'BIREFNET');self.assertTrue(x['manual_review_required'])
    def test_run_selected_new_derived_assets_and_no_source_change(self):
        r=self.analyze(character_id='character');original=self.assets.read_bytes(self.source['id']);prepared=self.s.prepare_job(dict(run_id=r['id'],mode='selected',backend='EXISTING_BG_REMOVE'))
        with patch.object(background_public,'run',side_effect=self.fake_run):result=self.s.run(self.ctx,prepared)
        self.assertEqual(len(result['results']),1);e=result['results'][0];self.assertEqual(e['review_status'],'UNREVIEWED');self.assertEqual(e['telemetry']['provider'],['CPUExecutionProvider']);self.assertNotEqual(e['output_asset_id'],self.source['id']);self.assertEqual(self.assets.get_metadata(e['output_asset_id'])['kind'],'derived');self.assertLess(e['metrics']['transparent_ratio'],1);self.assertGreater(e['metrics']['transparent_ratio'],0);self.assertEqual(self.assets.read_bytes(self.source['id']),original)
        with Image.open(io.BytesIO(self.assets.read_bytes(e['output_asset_id']))) as im:self.assertEqual(im.mode,'RGBA');self.assertEqual(im.size,(100,100))
        for key in ('mask_asset_id','edge_asset_id'):self.assertEqual(self.assets.get_metadata(e[key])['mime'],'image/png')
    def test_compare_only_distinct_available_engines_review_search(self):
        r=self.analyze(character_id='character')
        with self.assertRaises(ValueError):self.s.prepare_job(dict(run_id=r['id'],mode='compare',backends=['EXISTING_BG_REMOVE','BIREFNET']))
        self.owner.models[1].update(ready=True,missing=[])
        # The availability snapshot changed: save a new analysis, then compare.
        r=self.analyze(character_id='character');p=self.s.prepare_job(dict(run_id=r['id'],mode='compare',backends=['EXISTING_BG_REMOVE','BIREFNET']))
        with patch.object(background_public,'run',side_effect=self.fake_run):out=self.s.run(self.ctx,p)
        self.assertEqual(len(out['results']),2);r=self.s.get(r['id']);ident=r['results'][1]['id'];before=copy.deepcopy(self.relations.character_record)
        r=self.s.review(dict(id=r['id'],version=r['version'],result_id=ident,status='PASS',notes='Hair edge checked',preferred=True,character_relation=dict(character_id='character',use='clean reference')))
        self.assertEqual(sum(e['preferred'] for e in r['results']),1);self.assertEqual(r['results'][1]['character_relation']['asset_id'],ident);self.assertEqual(self.relations.character_record,before);self.assertEqual(self.s.get(r['id'])['results'][1]['review_status'],'PASS');self.assertEqual(len(self.s.repository.search(Query(text='Hair edge checked'))['items']),1)
        with self.assertRaises(ValueError):self.s.review(dict(id=r['id'],version=r['version']-1,result_id=ident,status='REJECT'))
    def test_cached_sha_stale_no_hash(self):
        r=self.analyze()
        with self.db.transaction() as con:con.execute('UPDATE assets SET sha256=? WHERE id=?',('cached-change',self.source['id']))
        with patch.object(self.assets,'read_bytes',side_effect=AssertionError('No file read for stale check')):
            self.assertTrue(self.s.get(r['id'])['stale'])
            with self.assertRaises(ValueError):self.s.prepare_job(dict(run_id=r['id'],mode='selected',backend='EXISTING_BG_REMOVE'))
    def test_color_crop_roi_and_related_snapshots(self):
        p=dict(left=20,top=20,right=80,bottom=80,width=60,height=60)
        self.relations.context=lambda b,source:dict(character=None,clothing=dict(id='dress',version=1,source_asset_id=source,items=[dict(name='long dress',material='lace')]),crop=dict(id='crop',version=1,source_asset_id=source,source_sha256=self.source['sha256'],stale=False,plan=dict(source_sha256=self.source['sha256'],source_size=[100,100],pixel_bounds=p,normalized_bounds=dict(x=.2,y=.2,width=.6,height=.6))),color=dict(id='color',version=1,source_asset_id=source,source_sha256=self.source['sha256'],stale=False,region=dict(source='MANUAL_RECT',pixel_bounds=p,normalized_bounds=dict(x=.2,y=.2,width=.6,height=.6))),qa=dict(id='qa',version=1,issues=[dict(category='BACKGROUND',observation='halo')]),gate=dict(id='gate',version=1,decision='REVIEW'),prompt=dict(id='prompt'),reference_ids=[])
        for mode in ('CROP_PLAN','COLOR_REGION'):
            r=self.analyze(region_mode=mode);self.assertEqual(r['region']['pixel_bounds']['width'],60);self.assertEqual(r['context']['qa']['issues'][0]['category'],'BACKGROUND');self.assertEqual(r['context']['gate']['decision'],'REVIEW')
            self.assertTrue(any('long hem' in note for note in r['cautions']))
            self.assertTrue(any('semi-transparent' in note for note in r['cautions']))
            self.assertTrue(any('Saved QA BACKGROUND' in note for note in r['cautions']))
            self.assertTrue(any('Saved Quality Gate: REVIEW' in note for note in r['cautions']))
    def test_no_batch_or_unknown_backend(self):
        r=self.analyze()
        for request in (dict(run_id=r['id'],mode='selected',backend='BIREFNET'),dict(run_id=r['id'],mode='compare',backends=['EXISTING_BG_REMOVE','EXISTING_BG_REMOVE']),dict(run_id=r['id'],mode='compare',backends=['EXISTING_BG_REMOVE']),(dict(run_id=r['id'],mode='batch',backend='EXISTING_BG_REMOVE'))):
            with self.assertRaises(ValueError):self.s.prepare_job(request)
    def test_single_pixel_proxies_are_finite(self):
        a=self.upload(Image.new('RGBA',(1,1),(255,255,255,255)))
        r=self.s.analyze(dict(source_asset_id=a['id']))
        self.assertEqual(r['characteristics']['edge_density_proxy'],0)
        self.assertEqual(metrics(Image.new('RGBA',(1,1),(255,255,255,255)))['alpha_edge_roughness_proxy'],0)

if __name__=='__main__':unittest.main(verbosity=2)
