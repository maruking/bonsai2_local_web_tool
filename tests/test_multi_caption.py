import base64
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from PIL import Image
from data_fixture import migrate,PROJECT
sys.path.insert(0,str(PROJECT))
from backend.services.assets import AssetService
from backend.services.database import DatabaseFactory
from backend.services.storage import Storage
from backend.services.job_context import JobCancelled
from backend.services.search import Query
from features.multi_caption.service import Service
from features.multi_caption.normalization import merge,parse_analysis
from features.multi_caption.engines import Engines


class FakeEngines:
    def settings(self):
        return dict(max_image_bytes=8388608,max_image_pixels=20000000,general_threshold=.35,character_threshold=.85)
    def availability(self):
        return [dict(id=e,status='AVAILABLE') for e in ('wd14','bonsai_vision')]
    def run(self, engine, path, options):
        if engine=='bonsai_vision':
            return dict(text='{"subjects":["a person"],"people_count":1}',analysis=dict(subjects=['a person'],people_count=1,clothing=['a dress']))
        rows=[dict(tag='1girl',category=0,confidence=.9),dict(tag='blue_hair',category=0,confidence=.8)]
        return dict(scores=rows,selected=dict(general=rows,character=[],rating=[]))


class MultiCaptionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.db=DatabaseFactory(self.root/'test.db');migrate(self.db.path)
        self.assets=AssetService(self.db,Storage(overrides={'project_data':self.root/'assets','temp':self.root/'staging'}))
        self.engines=FakeEngines();self.service=Service(self.db,self.assets,self.engines)
        out=io.BytesIO();Image.new('RGB',(32,32),'blue').save(out,format='PNG');self.raw=out.getvalue()
        self.source=self.service.upload(dict(name='sample.png',data=base64.b64encode(self.raw).decode()))
        self.body=self.service.prepare(dict(source_asset_id=self.source['id'],filename='sample.png',engines=['wd14','bonsai_vision']))
        self.ctx=SimpleNamespace(id='run-fixture',check=lambda:None,progress=lambda *a:None)

    def test_upload_limits_and_available_selection(self):
        self.assertEqual(self.assets.read_bytes(self.source['id']),self.raw)
        with self.assertRaises(ValueError):self.service.upload(dict(name='bad.png',data=base64.b64encode(b'not an image').decode()))
        with self.assertRaises(ValueError):self.service.prepare(dict(source_asset_id=self.source['id'],engines=['joycaption']))
        with self.assertRaises(ValueError):self.service.prepare(dict(source_asset_id=self.source['id'],engines=['wd14'],general_threshold=float('nan')))

    def test_partial_engine_failure_and_persistent_layers(self):
        real=self.engines.run
        def run(engine,*args):
            if engine=='bonsai_vision':raise RuntimeError('fixture engine failed')
            return real(engine,*args)
        self.engines.run=run
        result=self.service.run(self.ctx,self.body);self.assertEqual(result['status'],'PARTIAL')
        reopened=Service(self.db,self.assets,self.engines).get(self.ctx.id)
        self.assertIn('blue_hair',reopened['outputs']['pony'])
        self.assertEqual(reopened['normalized']['provenance']['tags'],'wd14')
        self.assertEqual([r['status'] for r in reopened['engines']],['ERROR','SUCCEEDED'])
        successful=next(r for r in reopened['engines'] if r['status']=='SUCCEEDED')
        self.assertEqual(json.loads(self.assets.read_bytes(successful['raw_asset_id'])),successful['raw'])
        self.assertTrue(all(key in reopened['outputs'] for key in ('pony','sdxl','flux','krea2','negative','avoid')))
        listing=self.service.repository.search(Query('blue_hair',{},1,0))
        self.assertEqual(len(listing['items']),1);self.assertNotIn('scores',json.dumps(listing));self.assertNotIn(str(self.root),json.dumps(listing))

    def test_cancel_preserves_completed_engine(self):
        real=self.engines.run
        def run(engine,*args):
            if engine=='bonsai_vision':raise JobCancelled('fixture cancellation')
            return real(engine,*args)
        self.engines.run=run
        with self.assertRaises(JobCancelled):self.service.run(self.ctx,self.body)
        record=self.service.get(self.ctx.id)
        self.assertEqual(record['status'],'CANCELLED')
        self.assertEqual(record['normalized']['engines']['bonsai_vision']['status'],'CANCELLED')
        self.assertIn('blue_hair',record['outputs']['pony'])

    def test_current_edits_saved_to_real_prompt_library(self):
        import prompt_library
        # Imported legacy images can have a .bin storage name and a valid image MIME.
        with self.db.connect() as conn:
            meta=self.assets.get_metadata(self.source['id'])
            old=self.assets.file_path(self.source['id'])
            new=old.with_suffix('.bin');old.rename(new)
            conn.execute('UPDATE assets SET relative_path=? WHERE id=?',(str(Path(meta['relative_path']).with_suffix('.bin')),self.source['id']))
        self.service.run(self.ctx,self.body);record=self.service.get(self.ctx.id)
        record['outputs']['flux']='Exact edited FLUX prompt'
        body=dict(id=record['id'],version=record['version'],outputs=record['outputs'],notes='user note',tags=['fixture'],character_id='manual-character',workflow_id='manual-workflow',variants=['flux','pony'])
        with patch.object(prompt_library,'DB',self.db.path),patch.object(prompt_library,'ASSETS',self.root/'prompt-assets'):
            saved=self.service.save_prompts(body)
            prompt=prompt_library.get(saved['saved'][0])
            self.assertEqual(prompt['prompt'],'Exact edited FLUX prompt')
            self.assertEqual(prompt['metadata']['type'],'IMAGE_PROMPT')
            self.assertEqual(prompt['metadata']['workflow_id'],'manual-workflow')
            self.assertEqual(prompt['metadata']['character_id'],'manual-character')
            self.assertTrue((prompt_library.ASSETS/prompt['reference']).is_file())
            source=next(a for a in prompt['assets'] if a['role']=='source_image')
            self.assertEqual((prompt_library.ASSETS/source['path']).read_bytes(),self.raw)
        self.assertEqual(len(saved['session']['saved']),2)
        with self.assertRaises(ValueError):self.service.save_session(body)
        reopened=self.service.get(record['id']);self.assertEqual(reopened['outputs']['flux'],'Exact edited FLUX prompt')

    def test_bonsai_off_and_conservative_normalization(self):
        available=Engines(SimpleNamespace(active=lambda:False)).availability()
        self.assertEqual(next(e for e in available if e['id']=='bonsai_vision')['status'],'UNAVAILABLE')
        self.assertEqual(next(e for e in available if e['id']=='joycaption')['status'],'NOT_CONFIGURED')
        parsed=parse_analysis('```json\n{"subjects":["a blue object"],"people_count":0}\n```')
        normalized,outputs=merge([dict(engine='bonsai_vision',status='SUCCEEDED',raw=dict(analysis=parsed))])
        self.assertEqual(outputs['negative'],'');self.assertEqual(outputs['pony'],'')
        self.assertIn('blue object',outputs['flux'])
        with self.assertRaises(ValueError):parse_analysis('not json')
        _,text_outputs=merge([dict(engine='wd14',status='SUCCEEDED',raw=dict(selected=dict(general=[dict(tag='english_text',confidence=.9)])))])
        self.assertIn('lettering',text_outputs['negative'])


if __name__=='__main__':unittest.main()
