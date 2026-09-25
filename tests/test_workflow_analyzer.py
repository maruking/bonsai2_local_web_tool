import json,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from data_fixture import migrate,PROJECT
sys.path.insert(0,str(PROJECT))
from backend.services.database import DatabaseFactory
from features.workflow_library.structure import structure
from features.workflow_library.service import WorkflowService
from features.workflow_library.public import WorkflowPublicService
from features.workflow_analyzer.analysis import build
from features.workflow_analyzer.service import Service
from features.workflow_analyzer.explanation import bounded
from backend.services.job_context import JobCancelled

class AnalyzerTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
  self.db=DatabaseFactory(self.root/'test.db');migrate(self.db.path)
  self.work=self.root/'workflows';self.work.mkdir();self.path=self.work/'one.json'
  self.data={'1':{'class_type':'CheckpointLoaderSimple','inputs':{'ckpt_name':'test.safetensors'}},'2':{'class_type':'CLIPTextEncode','inputs':{'clip':['1',1],'text':'test'}},'3':{'class_type':'EmptyLatentImage','inputs':{'width':512,'height':512,'batch_size':1}},'4':{'class_type':'KSampler','inputs':{'model':['1',0],'positive':['2',0],'negative':['2',0],'latent_image':['3',0],'steps':8,'cfg':3.5,'denoise':.7,'seed':1}},'5':{'class_type':'VAEDecode','inputs':{'samples':['4',0],'vae':['1',2]}},'6':{'class_type':'SaveImage','inputs':{'images':['5',0],'filename_prefix':'test'}},'7':{'class_type':'MysteryCustom','inputs':{'strength':.2}}}
  self.raw=json.dumps(self.data).encode();self.path.write_bytes(self.raw)
  config=self.root/'workflow.json';config.write_text(json.dumps(dict(path=str(self.work),root_id='fixture',max_files=5,max_file_bytes=1000000)))
  owner=WorkflowService(self.db,config);self.ctx=SimpleNamespace(id='job-fixture',check=lambda:None,progress=lambda *a:None)
  owner.scan(self.ctx,{})
  self.workflow=WorkflowPublicService(owner);self.ident=owner.repository.previous(str(self.path.resolve()))['id']
  self.models=SimpleNamespace(match_references=lambda refs:[dict(name=r['raw_filename'],type=r['type'],status='MISSING',storages={'R4':'MISSING','SB':'STORAGE_OFFLINE','GD':'MISSING'},match_type='none') for r in refs])
  self.calls=[]
  def completion(prompt,system,tokens):self.calls.append((prompt,system));return {'output':'A. Workflow概要\nこのWorkflowは画像生成の構成です。General guidanceを区別します。'}
  self.service=Service(self.db,self.workflow,self.models,completion,'fixture-model')
 def test_structure_parameters_and_original_preservation(self):
  a=self.service.analyze(self.ident);p=a['package']
  self.assertEqual(next(x['current'] for x in p['parameters'] if x['id']=='4:steps'),8)
  self.assertEqual(next(x['current'] for x in p['parameters'] if x['id']=='4:denoise'),.7)
  self.assertIn('7',p['unknown_nodes']);self.assertEqual(p['custom_nodes'][0]['known'],'UNKNOWN')
  self.assertEqual(p['flow'][0][0]['id'],'1');self.assertTrue(p['model_availability'])
  self.assertEqual(self.path.read_bytes(),self.raw);self.assertFalse(self.calls)
  self.assertEqual(self.service.get(a['id'])['freshness'],'CURRENT')
 def test_positional_widgets_exact_known_schema(self):
  raw=json.dumps({'nodes':[{'id':1,'type':'KSampler','inputs':[],'widgets_values':[42,'fixed',8,3.5,'euler','normal',.65]},{'id':2,'type':'Mystery','widgets_values':[8,.6]}],'links':[]}).encode()
  s=structure(raw,'fixture.json');self.assertEqual(s['nodes'][0]['parameters']['denoise'],.65)
  self.assertNotIn('steps',s['nodes'][1]['parameters']);self.assertEqual(s['nodes'][1]['parameters']['widget_0'],8)
  data=json.loads(raw);data['nodes'][0]['widgets_values']=[1,8,.7]
  self.assertNotIn('steps',structure(json.dumps(data).encode(),'x')['nodes'][0]['parameters'])
 def test_potential_issues_and_type_flow(self):
  data={'nodes':[{'id':1,'type':'EmptyLatentImage','inputs':[],'widgets_values':[8192,8192,16]},{'id':2,'type':'SaveImage','inputs':[{'name':'images','type':'IMAGE','link':1}]}],'links':[[1,1,0,2,0,'LATENT'],[2,99,0,2,0,'IMAGE']]}
  data['definitions']={'subgraphs':[{'id':'fixture-subgraph'}]}
  s=structure(json.dumps(data).encode(),'x');s.update(record=dict(id='x',name='x',workflow_type='IMAGE',category='',relative_path='x',status='READY',sha256='a',usage_summary='',notes='',warnings='',known_issues=''),sha256='a')
  p=build(s,[]);codes={i['code'] for i in p['issues']}
  self.assertTrue({'type_flow','dangling','resolution','large_batch_size','unexpanded_subgraph'}<=codes)
  self.assertTrue(all(i['severity']=='POTENTIAL ISSUE' for i in p['issues']))
 def test_stale_history_and_unavailable_source(self):
  first=self.service.analyze(self.ident);self.data['4']['inputs']['steps']=6;self.path.write_text(json.dumps(self.data))
  self.assertEqual(self.service.get(first['id'])['freshness'],'STALE')
  with self.assertRaises(ValueError):self.service.prepare(dict(analysis_id=first['id']))
  second=self.service.analyze(self.ident);self.assertNotEqual(first['workflow_hash'],second['workflow_hash'])
  self.assertEqual(len(self.service.history(self.ident)),2);self.assertEqual(self.service.get(second['id'])['freshness'],'CURRENT')
  self.path.unlink();self.assertEqual(self.service.get(first['id'])['freshness'],'SOURCE_UNAVAILABLE')
 def test_explain_and_question_are_one_snapshot_only(self):
  a=self.service.analyze(self.ident);self.service.explain(self.ctx,dict(analysis_id=a['id'],question='このdenoiseを下げると？'))
  r=self.service.get(a['id']);self.assertEqual(len(r['explanations']),1);self.assertIn('denoise',self.calls[0][0]);self.assertNotIn('class_type',self.calls[0][0])
  self.assertIn('General guidance',self.calls[0][1]);self.assertEqual(r['explanations'][0]['model'],'fixture-model')
  self.assertLessEqual(len(json.dumps(bounded(a['package']),ensure_ascii=False).encode()),24000)
 def test_parameter_notes_and_cancel_no_partial_explanation(self):
  a=self.service.analyze(self.ident);r=self.service.note(dict(analysis_id=a['id'],parameter_id='4:denoise',note='compare source retention',suggested='0.5'))
  self.assertEqual(r['parameter_notes'][0]['suggested'],'0.5')
  self.assertEqual(r['package']['parameters'],a['package']['parameters']);self.assertEqual(self.path.read_bytes(),self.raw)
  def stop():raise JobCancelled('cancel fixture')
  ctx=SimpleNamespace(id='cancel',check=stop,progress=lambda *a:None)
  with self.assertRaises(JobCancelled):self.service.explain(ctx,dict(analysis_id=a['id']))
  self.assertEqual(self.service.get(a['id'])['explanations'],[])

if __name__=='__main__':unittest.main()
