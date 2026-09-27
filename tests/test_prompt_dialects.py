import sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from data_fixture import PROJECT,migrate
sys.path.insert(0,str(PROJECT))
from backend.services.database import DatabaseFactory
from features.prompt_dialects.intent import normalize
from features.prompt_dialects.registry import registry,suggest
from features.prompt_dialects.renderer import convert
from features.prompt_dialects.service import Service
from features.prompt_dialects.adapters import source_intent,enrich
from features.metadata_export.collector import Collector


class DialectTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.db=DatabaseFactory(Path(self.tmp.name)/'db.sqlite');migrate(self.db.path)
  self.service=Service(self.db,{})
 def test_image_compare_and_negative_avoid(self):
  intent=normalize(dict(media_type='IMAGE',subject=['a princess'],hair=['long blonde hair'],scene='ruined castle',negative=['blurry'],avoid=['altering the crown']))
  out={x['dialect_id']:x for x in self.service.compare(dict(intent=intent,targets=['PONY','SDXL','FLUX','KREA2']))['outputs']}
  self.assertEqual(set(out),{'PONY','SDXL','FLUX','KREA2'})
  self.assertIn('long_blonde_hair',out['PONY']['prompt']);self.assertIn('blurry',out['PONY']['negative']);self.assertIn('altering the crown',out['PONY']['negative'])
  self.assertIn('ruined castle',out['FLUX']['prompt']);self.assertEqual(out['FLUX']['negative'],'');self.assertIn('Avoid blurry',out['FLUX']['avoid'])
  self.assertIn('blurry',out['SDXL']['negative']);self.assertEqual(out['KREA2']['status'],'READY')
 def test_lock_conflict_requires_resolution_without_mutating_intent(self):
  intent=normalize(dict(media_type='IMAGE',blocks=[dict(kind='HAIR',value='blonde hair',source='CHARACTER_LOCK',key='hair.color'),dict(kind='HAIR',value='black hair',source='USER',key='hair.color')]))
  self.assertEqual(convert(intent,'PONY')['status'],'CONFLICT')
  kept=convert(intent,'PONY',{'hair.color':'KEEP_LOCK'});self.assertIn('blonde_hair',kept['prompt']);self.assertNotIn('black_hair',kept['prompt'])
  changed=convert(intent,'PONY',{'hair.color':'EXPLICIT_OVERRIDE'});self.assertIn('black_hair',changed['prompt']);self.assertNotIn('blonde_hair',changed['prompt'])
  self.assertEqual(len(intent['blocks']),2)
 def test_variable_override_and_dedup(self):
  intent=normalize(dict(media_type='IMAGE',blocks=[dict(kind='CLOTHING',value='blue dress',source='CHARACTER_VARIABLE',key='outfit'),dict(kind='CLOTHING',value='black dress',source='USER',key='outfit'),dict(kind='CLOTHING',value='black dress',source='CLOTHING',key='other')]))
  result=convert(intent,'PONY');self.assertEqual(result['status'],'READY');self.assertEqual(result['prompt'].count('black_dress'),1);self.assertNotIn('blue_dress',result['prompt'])
 def test_video_presets_and_separation(self):
  intent=normalize(dict(media_type='VIDEO',subject=['the subject'],motion='walks forward',camera='slow pan',environment='rain',audio='footsteps',timeline=[dict(start=0,end=2,text='walk'),dict(start=2,end=4,text='turn')]))
  for target in ['MINIMAX_H3','WAN','LTX','SEEDANCE']:
   result=convert(intent,target);self.assertIn('walks forward',result['prompt']);self.assertIn('From 0 to 2 seconds',result['prompt'])
  self.assertIn('footsteps',convert(intent,'MINIMAX_H3')['prompt']);self.assertNotIn('footsteps',convert(intent,'WAN')['prompt'])
  with self.assertRaises(ValueError):convert(intent,'PONY')
  with self.assertRaises(ValueError):convert(normalize(dict(media_type='IMAGE',subject='x')),'WAN')
 def test_registry_and_unknown_model(self):
  self.assertEqual(registry()['GROK_IMAGINE']['status'],'NOT_CONFIGURED')
  self.assertEqual(suggest('flux2'),'FLUX');self.assertEqual(suggest('mystery'),'GENERIC')
 def test_text_and_caption_use_saved_normalized_only(self):
  intent,warnings=source_intent(dict(source_type='TEXT',text='A blonde princess'),{})
  self.assertEqual(intent['blocks'][0]['value'],'A blonde princess');self.assertTrue(warnings)
  record=dict(normalized=dict(subjects=['princess'],hair=['blonde hair']),source_asset_id='asset')
  owner=SimpleNamespace()
  with patch('features.prompt_dialects.adapters.import_module',return_value=SimpleNamespace(by_id=lambda _owner,_ident:record)):
   caption,_=source_intent(dict(source_type='MULTI_CAPTION',source_id='abc'),{'multi_caption':owner})
  self.assertEqual({b['source'] for b in caption['blocks']},{'MULTI_CAPTION'})
 def test_character_lock_and_preferred_reference(self):
  character=dict(id='c1',name='Mira',attributes=[dict(category='HAIR',name='hair_color',value='blonde',lock_state='LOCK'),dict(category='CLOTHING',name='outfit',value='blue dress',lock_state='VARIABLE')],preferences=dict(preferred_references=dict(face_identity='r1')))
  owner=SimpleNamespace(get=lambda ident,history:character)
  intent,_=source_intent(dict(source_type='CHARACTER',source_id='c1'),{'character_manager':owner})
  self.assertEqual(intent['relations']['reference_ids'],['r1'])
  self.assertEqual(next(x for x in intent['blocks'] if x['kind']=='HAIR')['source'],'CHARACTER_LOCK')
  intent['blocks'].append(dict(kind='HAIR',value='black',source='USER',key='hair_color'))
  self.assertEqual(convert(normalize(intent),'PONY')['status'],'CONFLICT')
 def test_video_plan_reuses_existing_a2_plan(self):
  from video_prompt import propose
  plan=propose(dict(subject='a person',pose='standing',environment='rain'),4)
  intent,_=source_intent(dict(source_type='VIDEO_PLAN',video_plan=plan,analysis=dict(subject='a person',environment='rain')), {})
  self.assertEqual(intent['media_type'],'VIDEO');self.assertTrue(intent['timeline'])
  self.assertIn('0.00 seconds',convert(intent,'MINIMAX_H3')['prompt'])
 def test_saved_relations_do_not_reanalyze(self):
  intent=normalize(dict(media_type='IMAGE',subject='person'))
  color=SimpleNamespace(get=lambda ident:dict(recipe=dict(status='READY',instruction='Change dress to navy. Preserve fabric texture.',avoid=['Do not alter hair.'])))
  clothing=SimpleNamespace(get=lambda ident:dict(items=[dict(item_id='one',name='dress',color='navy',material='silk',pattern='plain',condition='clean',decoration=[])]))
  crop=SimpleNamespace(get=lambda ident:dict(intent='PORTRAIT',target_ratio='9:16',plan=dict(shot_type='close-up',framing='face')))
  gate=SimpleNamespace(get=lambda ident:dict(package=dict(negative_candidates=[dict(text='blur')],avoid_instructions=['Avoid identity drift.'],retry_conditions=[])))
  value=enrich(intent,dict(clothing_id='c',color_id='r',composition_id='p',quality_gate_id='g'),dict(clothing_analyzer=clothing,color_recolor=color,composition_crop=crop,quality_gate=gate))
  sources={b['source'] for b in value['blocks']};self.assertTrue({'CLOTHING','COLOR_RECIPE','COMPOSITION','QUALITY_GATE'}<=sources)
  self.assertIn('Change dress to navy',convert(value,'FLUX')['prompt'])
 def test_color_recipe_against_hair_lock_needs_explicit_resolution(self):
  intent=normalize(dict(media_type='IMAGE',blocks=[dict(kind='HAIR',value='hair_color: blonde',source='CHARACTER_LOCK',key='hair_color')]))
  color=SimpleNamespace(get=lambda ident:dict(recipe=dict(status='READY',target_domain='hair',instruction='Change hair to black.',avoid=[])))
  value=enrich(intent,dict(color_id='r1'),dict(color_recolor=color))
  self.assertEqual(convert(value,'FLUX')['status'],'CONFLICT')
  self.assertEqual(convert(value,'FLUX',{'hair_color':'KEEP_LOCK'})['status'],'READY')
 def test_save_edited_prompt_and_history(self):
  intent=normalize(dict(media_type='IMAGE',subject='princess',relations=dict(character_id='char-1',reference_ids=['ref-1'])))
  body=dict(intent=intent,dialect_id='FLUX',edited=dict(prompt='User final prose',negative='',avoid='Avoid drift.'),notes='local',tags=['character'],save_prompt=True)
  with patch('features.prompt_dialects.service.prompts.save_prompt',return_value={'id':'new-prompt'}) as saved:
   record=self.service.save(body)
  self.assertEqual(record['prompt'],'User final prose');self.assertEqual(record['prompt_id'],'new-prompt');self.assertEqual(record['user_edited'],1)
  metadata=saved.call_args.args[0]['metadata'];self.assertEqual(metadata['dialect_version'],1);self.assertEqual(metadata['source_intent']['schema'],'maru.prompt.intent')
  self.assertEqual(len(self.service.repository.history('character')),1)
  self.assertEqual(self.service.repository.history('missing'),[])
 def test_no_source_record_modified(self):
  intent=normalize(dict(media_type='IMAGE',subject='one'))
  self.service.save(dict(intent=intent,dialect_id='SDXL'))
  with self.db.connect() as con:self.assertEqual(con.execute('SELECT count(*) FROM prompt_dialect_conversions').fetchone()[0],1)
 def test_metadata_export_reads_saved_prompt_dialect_fields(self):
  asset=dict(status='ready',relative_path='source.png',mime='image/png',width=10,height=10,sha256='cached',created_at='now',kind='original',root_id='project_data',source='fixture')
  assets=SimpleNamespace(get_metadata=lambda ident:asset,parent_id=lambda ident:None)
  collector=Collector(assets,{})
  collector.owner=lambda name,method,*args:dict(saved=[dict(prompt_id='p1')],tags=['tag']) if name=='multi_caption' else None
  prompt=dict(id='p1',version=1,prompt='Final',negative_prompt='',metadata=dict(dialect_id='FLUX',dialect_version=1,source_intent=normalize(dict(media_type='IMAGE',subject='person'))))
  with patch('features.metadata_export.collector.prompts.get_prompt',return_value=prompt):
   doc,_,_=collector.collect('a'*32,{'prompt'},'now')
  meta=doc['prompt']['data']['metadata'];self.assertEqual(meta['dialect_id'],'FLUX');self.assertEqual(meta['source_intent']['schema'],'maru.prompt.intent')


if __name__=='__main__':unittest.main()
