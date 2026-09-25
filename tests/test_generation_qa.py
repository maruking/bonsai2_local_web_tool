import base64,io,json,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image
from data_fixture import migrate,PROJECT
sys.path.insert(0,str(PROJECT))
from backend.services.database import DatabaseFactory
from backend.services.storage import Storage
from backend.services.assets import AssetService
from backend.services.search import Query
from backend.services.job_context import JobCancelled
from features.generation_qa.service import Service
from features.generation_qa.context import Contexts
from features.generation_qa.semantic import parse

class Backends:
 def config(self):return dict(max_image_bytes=8388608,max_image_pixels=20000000,metric_dimension=512)
 def availability(self):return dict(vision=dict(status='AVAILABLE'))
 def faces(self,path):return dict(face_count=0,faces=[],face_detection='AVAILABLE',face_backend='fixture CPU')
 def vision(self,*args):return dict(output=json.dumps(dict(summary='possible clothing boundary issue',issues=[dict(category='FACE',severity='HIGH',confidence=.7,observation='possible eye artifact',region='face')],character_differences=[dict(attribute_id='lock-hair',severity='MEDIUM',observation='possible hair color mismatch'),dict(attribute_id='variable-clothes',severity='HIGH',observation='different clothing')],prompt_differences=[dict(severity='LOW',observation='background may differ')],retry_suggestions=['手動で局所再生成を比較'])))

class GenerationQATests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
  self.db=DatabaseFactory(self.root/'test.db');migrate(self.db.path)
  self.assets=AssetService(self.db,Storage(overrides={'project_data':self.root/'assets','temp':self.root/'staging'}));self.backends=Backends()
  self.context=dict(character=dict(id='character-a',name='Fixture',locks=[dict(id='lock-hair',name='Hair',value='blue',lock_state='LOCK')],variables=[dict(id='variable-clothes',name='Clothing',value='dress',lock_state='VARIABLE')],reference_ids=['ref-a']),prompt=dict(id='prompt-a',version=3,prompt='A person outdoors',negative_prompt='',tags=[],model_type='test'))
  self.service=Service(self.db,self.assets,self.backends,SimpleNamespace(snapshot=lambda body:json.loads(json.dumps(self.context))),'fixture-model')
  out=io.BytesIO();Image.new('RGB',(80,60),'gray').save(out,format='PNG');self.raw=out.getvalue();self.source=self.service.upload(dict(name='QA.png',data=base64.b64encode(self.raw).decode()))
  self.ctx=SimpleNamespace(id='technical-1',check=lambda:None,progress=lambda *a:None)
  self.body=self.service.prepare(dict(source_asset_id=self.source['id'],mode='CHARACTER'))
 def technical(self):self.service.technical(self.ctx,self.body);return self.service.get(self.ctx.id)
 def test_upload_cpu_metrics_and_immutable_source(self):
  r=self.technical();self.assertEqual(r['metrics']['width'],80);self.assertEqual(r['metrics']['height'],60);self.assertEqual(r['metrics']['face_count'],0)
  self.assertEqual(r['metrics']['source_sha256'],self.source['sha256']);self.assertEqual(self.assets.read_bytes(self.source['id']),self.raw)
  self.assertEqual(r['decision'],'REVIEW');self.assertIsNone(r['metrics']['identity_similarity']);self.assertEqual(r['ai_status'],'NOT_RUN')
  with self.assertRaises(ValueError):self.service.upload(dict(name='x.png',data=base64.b64encode(b'invalid').decode()))
 def test_character_lock_and_prompt_snapshot(self):
  r=self.technical();self.context['character']['locks'][0]['value']='changed';self.context['prompt']['prompt']='changed'
  reopened=self.service.get(r['id']);self.assertEqual(reopened['context']['character']['locks'][0]['value'],'blue');self.assertEqual(reopened['context']['prompt']['version'],3);self.assertEqual(reopened['context']['prompt']['prompt'],'A person outdoors')
  self.service.vision(SimpleNamespace(id='vision-1',check=lambda:None,progress=lambda *a:None),dict(run_id=r['id']))
  result=self.service.get(r['id']);self.assertEqual(result['candidate'],'RETRY');self.assertEqual(result['ai_status'],'SUCCEEDED')
  self.assertTrue(any(i.get('attribute_id')=='lock-hair' for i in result['issues']));self.assertFalse(any(i.get('attribute_id')=='variable-clothes' for i in result['issues']))
  self.assertEqual(result['metrics'],r['metrics']);self.assertEqual(result['observations'][0]['parsed']['rejected_comparisons'],1)
 def test_user_dismiss_severity_decision_and_search(self):
  r=self.technical();i=r['issues'][0]
  saved=self.service.save(dict(id=r['id'],version=r['version'],overrides={i['id']:dict(status='Dismissed',severity='HIGH')},decision='RETRY',notes='QA manual test'))
  self.assertEqual(saved['issues'][0]['status'],'Dismissed');self.assertEqual(saved['issues'][0]['severity'],i['severity']);self.assertEqual(saved['decision'],'RETRY')
  saved=self.service.save(dict(id=r['id'],version=saved['version'],overrides={},decision='REVIEW',notes='QA manual test'))
  self.assertEqual(saved['decision'],'REVIEW');self.assertTrue(saved['decision_manual'])
  page=self.service.repository.search(Query('manual',{},10,0));self.assertEqual(len(page['items']),1);self.assertNotIn(str(self.root),json.dumps(page))
  with self.assertRaises(ValueError):self.service.save(dict(id=r['id'],version=r['version']))
 def test_invalid_ai_preserves_cpu_and_raw(self):
  r=self.technical();self.backends.vision=lambda *a:dict(output='not JSON')
  with self.assertRaises(ValueError):self.service.vision(SimpleNamespace(id='bad',check=lambda:None,progress=lambda *a:None),dict(run_id=r['id']))
  saved=self.service.get(r['id']);self.assertEqual(saved['ai_status'],'ERROR');self.assertEqual(saved['metrics'],r['metrics']);self.assertEqual(saved['observations'][0]['raw_text'],'not JSON')
  with self.assertRaises(ValueError):parse('{}',{})
 def test_cancel_and_abrupt_job_recovery(self):
  r=self.technical()
  def stop():raise JobCancelled('fixture stop')
  with self.assertRaises(JobCancelled):self.service.vision(SimpleNamespace(id='cancel',check=stop),dict(run_id=r['id']))
  self.assertEqual(self.service.get(r['id'])['ai_status'],'CANCELLED')
  self.service.repository.ai_start(r['id'],'abrupt')
  reopened=self.service.get(r['id'],SimpleNamespace(get=lambda _:dict(status='interrupted')));self.assertEqual(reopened['ai_status'],'INTERRUPTED')
  self.assertEqual(self.service.prepare_vision(dict(run_id=r['id']))['run_id'],r['id'])
 def test_manual_decision_survives_ai_and_no_context_comparison(self):
  r=self.technical();r=self.service.save(dict(id=r['id'],version=r['version'],decision='PASS'))
  self.service.vision(SimpleNamespace(id='after-edit',check=lambda:None,progress=lambda *a:None),dict(run_id=r['id']))
  saved=self.service.get(r['id']);self.assertEqual(saved['decision'],'PASS');self.assertEqual(saved['candidate'],'RETRY')
  result=parse(self.backends.vision()['output'],{});self.assertFalse(any(i['kind']!='issues' for i in result['issues']))
 def test_public_context_snapshot_reference_and_variable_separation(self):
  c=dict(id='c',name='name',updated_at='now',main_reference_id='r',references=[dict(id='r',type='ORIGINAL',asset='c/original/r.png')],attributes=[dict(id='l',lock_state='LOCK',value='blue'),dict(id='v',lock_state='VARIABLE',value='dress')])
  p=dict(id='p',version=4,title='prompt',prompt='blue hair',negative_prompt='',tags=['blue'],model='model',model_type='FLUX',metadata={},reference='reference.png')
  with patch('features.generation_qa.context.characters.get_character_profile',return_value=c),patch('features.generation_qa.context.prompts.get_prompt',return_value=p):
   result=Contexts(None,None).snapshot(dict(mode='PROMPT_RESULT',character_id='c',prompt_id='p'))
  self.assertEqual(result['character']['reference_ids'],['r']);self.assertEqual(result['character']['locks'][0]['id'],'l');self.assertEqual(result['character']['variables'][0]['id'],'v');self.assertEqual(result['prompt']['version'],4)
  with self.assertRaises(ValueError):Contexts(None,None).snapshot(dict(mode='CHARACTER'))

if __name__=='__main__':unittest.main()
