"""Workflow parser and incremental scan fixtures use an isolated source tree and DB."""
import hashlib,json,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from data_fixture import migrate,PROJECT
sys.path.insert(0,str(PROJECT))
from backend.services.database import DatabaseFactory
from backend.services.search import Query
from backend.services.job_context import JobCancelled
from features.workflow_library.parser import parse
from features.workflow_library.service import WorkflowService

def ui(model='model.safetensors'):
 return {'version':0.4,'nodes':[{'id':1,'type':'CheckpointLoaderSimple','widgets_values':[model],'inputs':[{'name':'ckpt_name','widget':{'name':'ckpt_name'}}]},{'id':2,'type':'KSampler','widgets_values':[42,20,7.0,'euler','normal',1.0],'inputs':[{'name':'seed','widget':{'name':'seed'}},{'name':'steps','widget':{'name':'steps'}},{'name':'cfg','widget':{'name':'cfg'}},{'name':'sampler_name','widget':{'name':'sampler_name'}},{'name':'scheduler','widget':{'name':'scheduler'}},{'name':'denoise','widget':{'name':'denoise'}}]},{'id':3,'type':'MarkdownNote','widgets_values':['<script>alert(1)</script>'],'inputs':[]},{'id':4,'type':'CustomUnknown','inputs':[],'widgets_values':[]}],'links':[[1,1,0,2,0,'MODEL']]}

class WorkflowTests(unittest.TestCase):
 def setUp(self):
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.home=Path(tmp.name);self.root=self.home/'workflows';self.root.mkdir();self.db=DatabaseFactory(self.home/'shared.db');migrate(self.db.path)
  cfg=json.loads((PROJECT/'config/features/workflow_library.json').read_text());cfg['path']=str(self.root);self.config=self.home/'workflow.json';self.config.write_text(json.dumps(cfg))
  self.service=WorkflowService(self.db,self.config);self.context=SimpleNamespace(check=lambda:None,progress=lambda *a:None)
 def file(self,name,data):
  p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(data),encoding='utf-8');return p
 def scan(self,body=None):return self.service.scan(self.context,body or {})
 def test_ui_api_unknown_nodes_and_model_provenance(self):
  parsed=parse(json.dumps(ui()).encode(),'fixture.json');self.assertEqual(parsed['format'],'ui');self.assertEqual(parsed['link_count'],1);self.assertEqual(parsed['node_count'],4);self.assertEqual(parsed['models'][0]['type'],'Checkpoint');self.assertEqual(parsed['models'][0]['normalized_filename'],'model.safetensors');self.assertIn('CustomUnknown',parsed['custom_types']);self.assertIn('<script>',parsed['notes'][0]['text']);self.assertEqual(parsed['settings']['steps'],20)
  api={'1':{'class_type':'LoraLoader','inputs':{'lora_name':'sub\\TestLoRA.safetensors'}},'2':{'class_type':'SaveImage','inputs':{'images':['1',0]}}};parsed=parse(json.dumps(api).encode(),'api.json');self.assertEqual(parsed['format'],'api');self.assertEqual(parsed['models'][0]['normalized_filename'],'testlora.safetensors');self.assertEqual(parsed['models'][0]['type'],'LoRA');self.assertEqual(parsed['link_count'],1)
  nested={'nodes':[{'id':1,'type':'Power Lora Loader (rgthree)','widgets_values':[{'lora':'sub\\extra.safetensors'}],'inputs':[]}],'links':[]};parsed=parse(json.dumps(nested).encode(),'nested.json');self.assertEqual(parsed['models'][0]['type'],'LoRA');self.assertEqual(parsed['models'][0]['normalized_filename'],'extra.safetensors')
 def test_incremental_missing_rename_metadata_and_source_bytes(self):
  a=self.file('one/a.json',ui());b=self.file('sidecar.json',{'trace':[1,2]});original=a.read_bytes();first=self.scan();self.assertEqual((first['new'],first['ignored_non_workflow']),(1,1));row=self.service.repository.previous(str(a));ident=row['id'];self.service.repository.edit(ident,{'name':'Manual name','workflow_type':'OTHER','category':'H3','usage_summary':'Manual purpose','tags_json':['I2V']})
  self.assertEqual(self.scan()['unchanged'],1);self.assertEqual(a.read_bytes(),original)
  moved=self.root/'two/a.json';moved.parent.mkdir();a.rename(moved);r=self.scan();self.assertEqual(r['renamed'],1);self.assertEqual(self.service.repository.previous(str(moved))['id'],ident)
  changed=ui('new.safetensors');moved.write_text(json.dumps(changed));r=self.scan();self.assertEqual(r['changed'],1);detail=self.service.repository.detail(ident);self.assertEqual(detail['category'],'H3');self.assertEqual(detail['name'],'Manual name');self.assertEqual(detail['workflow_type'],'OTHER');self.assertEqual(detail['usage_summary'],'Manual purpose');self.assertEqual(detail['models'][0]['raw_filename'],'new.safetensors')
  moved.unlink();self.scan();self.assertEqual(self.service.repository.previous(str(moved))['status'],'MISSING');self.assertEqual(b.read_text(),json.dumps({'trace':[1,2]}))
 def test_parse_error_isolation_and_repair(self):
  bad=self.root/'bad.json';bad.write_text('{bad',encoding='utf-8');self.file('good.json',ui());r=self.scan();self.assertEqual(r['parse_error'],1);self.assertEqual(r['new'],1);self.assertEqual(self.service.repository.previous(str(bad))['status'],'PARSE_ERROR');bad.write_text(json.dumps(ui()));self.scan();self.assertEqual(self.service.repository.previous(str(bad))['status'],'READY')
 def test_search_filters_paging_and_raw_readonly(self):
  for i in range(54):self.file('H3/'+str(i)+'.json',ui('H3Model.safetensors'))
  self.scan();first=self.service.repository.search(Query('H3Model',{'folder':'H3','has_model':True},25,0));second=self.service.repository.search(Query('H3Model',{'folder':'H3'},25,25));self.assertEqual(first['next_offset'],25);self.assertFalse({x['record_id'] for x in first['items']}&{x['record_id'] for x in second['items']});self.assertEqual(len(self.service.repository.folders()),1)
  ident=first['items'][0]['record_id'];raw=self.service.raw(ident);self.assertTrue(raw['read_only']);self.assertIn('CheckpointLoaderSimple',raw['text']);self.assertIn('<script>alert(1)</script>',raw['text'])
 def test_source_transaction_cancel_preserves_prior_models(self):
  a=self.file('a.json',ui());self.scan();old=self.service.repository.previous(str(a));a.write_text(json.dumps(ui('new.safetensors')));raw=a.read_bytes();parsed=parse(raw,a.name);file=dict(root_id='comfyui_workflows',full_path=str(a),relative_path=a.name,filename=a.name,size=len(raw),mtime=a.stat().st_mtime,sha256=hashlib.sha256(raw).hexdigest());calls=[0]
  def cancel():
   calls[0]+=1
   if calls[0]>2:raise JobCancelled('fixture')
  with self.assertRaises(JobCancelled):self.service.repository.upsert(file,parsed,cancel)
  self.assertEqual(self.service.repository.previous(str(a))['sha256'],old['sha256'])
  self.assertEqual(self.service.repository.detail(old['id'])['models'][0]['raw_filename'],'model.safetensors')

if __name__=='__main__':unittest.main()
