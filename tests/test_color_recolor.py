import base64,copy,io,json,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from data_fixture import migrate,PROJECT
sys.path.insert(0,str(PROJECT))
from PIL import Image,ImageDraw
import character_manager as cm
import prompt_library as lib
from backend.services.database import DatabaseFactory
from backend.services.assets import AssetService
from backend.services.storage import Storage
from backend.services.search import Query
from features.character_manager.advanced import Service as CharacterService
from features.character_manager import clothing_public
from features.clothing_analyzer.service import Service as ClothingService
from features.clothing_analyzer.relations import Relations as ClothingRelations
from features.clothing_analyzer import schema
from features.composition_crop.service import Service as CropService
from features.composition_crop.relations import Relations as CropRelations
from features.color_recolor.service import Service,config
from features.color_recolor.relations import Relations
from features.color_recolor import colors,extraction

class ColorTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);root=Path(tmp.name);self.db=DatabaseFactory(root/'test.db');migrate(self.db.path)
        for mod,key,val in [(cm,'DB',self.db.path),(cm,'ASSETS',root/'chars'),(lib,'DB',self.db.path),(lib,'ASSETS',root/'prompts'),(lib,'DATA',root)]:
            p=patch.object(mod,key,val);p.start();self.addCleanup(p.stop)
        cm.init();lib.init();self.c=cm.save_character(dict(name='Palette fixture'))
        cm.attribute(dict(character_id=self.c['id'],category='CLOTHING',name='Clothing Color',value='white dress',lock_state='VARIABLE',source='USER_DEFINED'))
        self.assets=AssetService(self.db,Storage(dict(project_data=root/'data',characters=cm.ASSETS,prompt_assets=lib.ASSETS,temp=root/'staging')))
        self.char=CharacterService(self.db,self.assets,SimpleNamespace(method=lambda m:m,history=lambda c:{}));self.services={'character_manager':self.char}
        self.relations=Relations(self.services,self.assets);self.relations.dialects=lambda:['pony','sdxl','flux','krea2','generic'];self.s=Service(self.db,self.assets,self.relations)
        im=Image.new('RGBA',(200,200),'white');d=ImageDraw.Draw(im);d.rectangle((60,50,139,149),fill='#D4AF37');d.rectangle((80,70,119,129),fill='red');self.im=im;self.source=self.upload(im)
    def upload(self,im,fmt='PNG'):
        out=io.BytesIO();im.save(out,format=fmt);return self.s.upload(dict(name='fixture.'+fmt.lower(),data=base64.b64encode(out.getvalue()).decode()))
    def analyze(self,**b):return self.s.analyze(dict(source_asset_id=self.source['id'],character_id=self.c['id'],**b))
    def recipe(self,r,**kw):
        e=next((p for p in r['palette'] if p['hex']=='#FFFFFF'),r['palette'][0]);b=dict(id=r['id'],version=r['version'],mappings=[dict(palette_id=e['palette_id'],action='change',target='#000080')]);b.update(kw);return self.s.recipe(b)
    def clothing(self):
        s=ClothingService(self.db,self.assets,ClothingRelations(self.services),lambda *a:(_ for _ in ()).throw(AssertionError('No Vision')),'OFF');self.services['clothing_analyzer']=s
        r=s.create(dict(source_asset_id=self.source['id'],character_id=self.c['id']));items=schema.items([dict(item_id='dress',category='DRESS',name='dress',color='white / gold',material='satin-like')]);return s.save(dict(id=r['id'],version=r['version'],items=items,layers=[],notes=''))
    def test_upload_formats_and_deterministic_bounded_palette(self):
        for fmt in ('PNG','JPEG','WEBP'):
            a=self.upload(self.im.convert('RGB'),fmt);r=self.s.analyze(dict(source_asset_id=a['id']));self.assertGreater(len(r['palette']),1);self.assertLessEqual(len(r['palette']),8)
        r=self.analyze();self.assertEqual(r['palette'],self.analyze()['palette']);self.assertAlmostEqual(sum(x['pixel_ratio'] for x in r['palette']),1)
        reg=extraction.region('WHOLE_IMAGE',None,(1200,800));v=extraction.extract(Image.new('RGB',(1200,800),'red'),reg,config());self.assertLessEqual(max(v['sampling']['size']),512)
    def test_alpha_hidden_rgb_and_threshold(self):
        im=Image.new('RGBA',(30,10),(255,0,0,0));ImageDraw.Draw(im).rectangle((10,0,19,9),fill=(0,255,0,100));ImageDraw.Draw(im).rectangle((20,0,29,9),fill=(0,0,255,255));a=self.upload(im)
        r=self.s.analyze(dict(source_asset_id=a['id'],alpha_threshold=128));self.assertEqual([p['hex'] for p in r['palette']],['#0000FF']);self.assertEqual(r['sampling']['excluded_samples'],200)
        r=self.s.analyze(dict(source_asset_id=a['id'],alpha_threshold=50));self.assertEqual(len(r['palette']),2)
        with self.assertRaises(ValueError):self.s.analyze(dict(source_asset_id=a['id'],alpha_threshold=0))
        a=self.upload(Image.new('RGBA',(10,10),(255,0,0,0)))
        with self.assertRaises(ValueError):self.s.analyze(dict(source_asset_id=a['id']))
    def test_background_separate_primary(self):
        r=self.analyze();white=next(p for p in r['palette'] if p['hex']=='#FFFFFF');self.assertEqual(white['role'],'BACKGROUND');self.assertTrue(white['background_candidate']);self.assertEqual(next(p for p in r['palette'] if p['role']=='PRIMARY')['hex'],'#D4AF37')
    def test_color_science_known_values_and_delta(self):
        for value,expected in [('#FFFFFF',[100,0,0]),('#000000',[0,0,0]),('#FF0000',[53.2408,80.0925,67.2032])]:
            c=colors.color(value)
            for a,b in zip(c['lab'],expected):self.assertAlmostEqual(a,b,places=3)
        d=colors.compare('#FFFFFF','#000080',config());self.assertAlmostEqual(d['delta_e'],118.39,places=2);self.assertFalse(d['hue_defined']);self.assertEqual(d,colors.compare([255,255,255],[0,0,128],config()));self.assertEqual(colors.compare('#FFFFFF','#FFFFFF',config())['delta_e'],0)
        self.assertEqual(colors.color('#FF0000')['hsv'],[0,100,100]);self.assertEqual(colors.color('#393939')['name'],'dark gray');self.assertAlmostEqual(colors.compare('#FF0000','#00FF00',config())['hue_shift'],120);self.assertEqual(colors.compare('#FFFFFF','#FEFEFE',config())['difference'],'SMALL')
        for invalid in ('navy','#FFF',[256,0,0],[True,0,0]):
            with self.assertRaises(ValueError):colors.color(invalid)
    def test_preserve_target_conflict_and_item_domain(self):
        r=self.analyze()
        with self.assertRaises(ValueError):self.recipe(r,target_domain='background')
        self.assertEqual(self.recipe(r,target_domain='background',preserve_regions=['skin'])['recipe']['status'],'READY')
        c=self.clothing();r=self.s.analyze(dict(source_kind='clothing',source_id=c['id'],scope='CLOTHING_ITEM',item_id='dress'))
        with self.assertRaises(ValueError):self.recipe(r,target_domain='background',preserve_regions=[])
    def test_manual_roi_no_new_asset(self):
        before=self.assets.read_bytes(self.source['id']);r=self.analyze(scope='MANUAL_REGION',bounds=dict(x=.4,y=.35,width=.2,height=.3));self.assertEqual([p['hex'] for p in r['palette']],['#FF0000']);self.assertEqual(r['region']['source'],'MANUAL_RECT');self.assertEqual(r['region']['pixel_bounds']['width'],40);self.assertEqual(before,self.assets.read_bytes(self.source['id']))
        with self.assertRaises(ValueError):self.analyze(scope='MANUAL_REGION',bounds=dict(x=float('nan'),y=0,width=1,height=1))
    def test_crop_public_roi_and_stale_version(self):
        rel=CropRelations(self.services,self.assets);rel.measure=lambda raw,policy:dict(faces=[],face_detection='FIXTURE');s=CropService(self.db,self.assets,rel,lambda *a:(_ for _ in ()).throw(AssertionError('No Vision')),'OFF');self.services['composition_crop']=s
        c=s.analyze(dict(source_asset_id=self.source['id'],target_ratio='2:3'));c=s.save(dict(id=c['id'],version=c['version'],bounds=dict(x=.4,y=.35,width=.2,height=.3),lock_ratio=True));r=self.s.analyze(dict(source_kind='crop',source_id=c['id'],scope='CROP_REGION'));self.assertEqual(r['region']['source'],'CROP_PLAN');self.assertEqual([p['hex'] for p in r['palette']],['#FF0000'])
        s.save(dict(id=c['id'],version=c['version'],bounds=dict(x=.2,y=.35,width=.2,height=.3),lock_ratio=True));self.assertTrue(self.s.get(r['id'])['stale'])
    def test_clothing_auxiliary_and_manual_metadata_separate(self):
        c=self.clothing();r=self.s.analyze(dict(source_kind='clothing',source_id=c['id'],scope='CLOTHING_ITEM',item_id='dress'));self.assertIn('NOT an item-only',r['warning']);self.assertEqual(r['target_item']['color'],'white / gold');self.assertEqual(r['region']['source'],'CLOTHING_METADATA')
        r=self.s.analyze(dict(source_kind='clothing',source_id=c['id'],scope='CLOTHING_ITEM',item_id='dress',use_manual_region=True,bounds=dict(x=.4,y=.35,width=.2,height=.3)));self.assertEqual(r['palette'][0]['hex'],'#FF0000');self.assertEqual(r['region']['source'],'MANUAL_RECT');self.assertEqual(self.services['clothing_analyzer'].repository.get(c['id']),c)
    def test_lock_variable_override_and_stale_character(self):
        r=self.recipe(self.analyze());self.assertEqual(r['recipe']['status'],'READY');a=cm.all_for(self.c['id'])['attributes'][0];cm.attribute(dict(a,character_id=self.c['id'],lock_state='LOCK'));self.assertTrue(self.s.get(r['id'])['stale'])
        with self.assertRaises(ValueError):self.recipe(r)
        r=self.recipe(self.analyze());self.assertEqual(r['recipe']['status'],'BLOCKED_LOCK');self.assertEqual(r['recipe']['prompt'],'')
        with self.assertRaises(ValueError):self.s.save_prompt(dict(id=r['id'],version=r['version']))
        before=cm.all_for(self.c['id']);r=self.recipe(r,override_lock=True);self.assertEqual(r['recipe']['status'],'READY');self.assertTrue(r['recipe']['lock_warnings']);self.assertEqual(before,cm.all_for(self.c['id']))
    def test_hair_lock_and_whole_unknown(self):
        cm.attribute(dict(character_id=self.c['id'],category='APPEARANCE',name='Hair Color',value='pink',lock_state='LOCK',source='USER_DEFINED'))
        for domain in ('hair','whole','other'):
            r=self.recipe(self.analyze(),target_domain=domain);self.assertEqual(r['recipe']['status'],'BLOCKED_LOCK')
    def test_preserve_gold_and_all_dialects_prompt_new_only(self):
        r=self.analyze();w=next(p for p in r['palette'] if p['hex']=='#FFFFFF');g=next(p for p in r['palette'] if p['hex']=='#D4AF37');before=cm.all_for(self.c['id']);old=lib.save(dict(title='Existing',type='Image',prompt='do not overwrite'))
        for model in self.relations.dialects():
            r=self.recipe(r,model=model,mappings=[dict(palette_id=g['palette_id'],action='preserve'),dict(palette_id=w['palette_id'],action='change',target=[0,0,128])]);p=r['recipe'];self.assertIn('navy blue',p['prompt']);self.assertIn('Keep gold (#D4AF37)',p['prompt']);self.assertIn('Do not alter skin',p['prompt']);self.assertTrue(p['preserve_luminance']);self.assertFalse(p['pixel_execution']);self.assertIn('Change clothing',p['prompt']) if model in ('flux','krea2','generic') else self.assertNotIn('Change clothing',p['prompt'])
        new=self.s.save_prompt(dict(id=r['id'],version=r['version']));self.assertNotEqual(new['id'],old['id']);self.assertEqual(lib.get(old['id']),old);self.assertEqual(new['metadata']['source_asset_id'],self.source['id']);self.assertEqual(before,cm.all_for(self.c['id']))
    def test_save_reload_numeric_immutable_search_and_conflict(self):
        r=self.analyze();entry=copy.deepcopy(r['palette'][0]);r=self.s.save(dict(id=r['id'],version=r['version'],palette=[dict(palette_id=entry['palette_id'],role='ACCENT',name='reviewed white',notes='retained',rgb=[1,2,3])],notes='color fixture saved'));self.assertEqual(r['palette'][0]['rgb'],entry['rgb']);self.assertEqual(self.s.get(r['id'])['palette'],r['palette']);self.assertEqual(len(self.s.repository.search(Query(text='reviewed white'))['items']),1)
        with self.assertRaises(ValueError):self.s.save(dict(id=r['id'],version=1))
    def test_cached_sha_stale_without_read_hash(self):
        r=self.analyze()
        with self.db.transaction() as con:con.execute('UPDATE assets SET sha256=? WHERE id=?',('cached-only-change',self.source['id']))
        with patch.object(self.assets,'read_bytes',side_effect=AssertionError('No rehash')):
            self.assertTrue(self.s.get(r['id'])['stale'])
            with self.assertRaises(ValueError):self.recipe(r)
    def test_reference_state_snapshot_changes(self):
        raw=self.assets.read_bytes(self.source['id']);c=cm.add_reference(dict(character_id=self.c['id'],filename='fixture.png',data=base64.b64encode(raw).decode(),type='ORIGINAL',view_angle='FRONT',framing='FULL_BODY'));rid=c['references'][0]['id'];state=clothing_public.save_state(self.char,c['id'],'white dress',dict(items=[],reference_ids=[rid]))
        r=self.s.analyze(dict(source_kind='reference',source_id=rid,character_id=c['id'],state_id=state['id']));self.assertEqual(r['context']['reference_ids'],[rid]);self.assertEqual(r['context']['state']['name'],'white dress')
        with self.db.transaction() as con:con.execute('UPDATE character_clothing_states SET name=? WHERE id=?',('changed',state['id']))
        self.assertTrue(self.s.get(r['id'])['stale'])
    def test_qa_gate_saved_only(self):
        qa=dict(id='qa',version=1,source_asset_id=self.source['id'],context={},issues=[dict(category='COLOR',observation='fixture'),dict(category='LIGHTING'),dict(category='CLOTHING'),dict(category='BODY')]);gate=dict(id='gate',version=1,qa=qa,package=dict(avoid_instructions=['saved avoid'],retry_conditions=['saved retry']),decision='REVIEW')
        self.relations.qa=lambda ident:qa if ident else None;self.relations.gate=lambda ident:gate if ident else None;r=self.s.analyze(dict(source_kind='qa',source_id='qa',gate_id='gate'));self.assertEqual(len(r['context']['qa']['issues']),3);r=self.recipe(r);self.assertEqual(r['recipe']['gate']['package'],gate['package'])

if __name__=='__main__':unittest.main(verbosity=2)
