import unittest,tempfile,json,sys,hashlib,sqlite3
from pathlib import Path
from types import SimpleNamespace
from data_fixture import migrate,PROJECT
sys.path.insert(0,str(PROJECT));sys.path.insert(0,str(PROJECT/'scripts'))
from backend.services.database import DatabaseFactory
from backend.repositories.chat import ChatRepository
from backend.services.search import Query,SearchService,result,page
from backend.services.job_context import JobCancelled
from features.chat_archive_rag.service import KnowledgeService
from features.chat_archive_rag.chunking import parse
from integrate_chat import transfer
class Stage6Tests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name);self.archive=self.root/'archive';self.archive.mkdir();self.db=DatabaseFactory(self.root/'shared.db');migrate(self.db.path)
  self.config=self.root/'config.json';cfg=json.loads((PROJECT/'config/features/chat_archive_rag.json').read_text());cfg.update(folders=[{'id':'test','path':str(self.archive),'collection':'Test'}],include_internal_chat=False);self.config.write_text(json.dumps(cfg))
  self.calls=[]
  def completion(prompt,system,tokens):self.calls.append((prompt,system));return {'output':'Archiveの記録は合成テスト資料です。[1]','ttft_seconds':.1}
  self.service=KnowledgeService(self.db,self.config,ChatRepository(self.db.connect),completion);self.ctx=SimpleNamespace(check=lambda:None,progress=lambda *a:None)
 def file(self,name,text):p=self.archive/name;p.write_text(text,encoding='utf-8');return p
 def index(self,body=None):return self.service.index(self.ctx,body or {})
 def test_incremental_changed_missing_reconnect_duplicate_original_readonly(self):
  a=self.file('a.md','# MiniMax H3\n\n## Face Refine\n顔補正について検討しました。');b=self.file('b.md',a.read_text());before=a.read_bytes();first=self.index();self.assertEqual(first['new'],2);ids={x['id'] for x in self.service.repository.sources()['items']};self.assertTrue(all(x['duplicates']==2 for x in self.service.repository.sources()['items']));self.assertEqual(self.index()['unchanged'],2);self.assertEqual(a.read_bytes(),before)
  b.write_text('# Changed\nNew facts');self.assertEqual(self.index()['changed'],1);b.unlink();self.index();self.assertEqual(self.service.status()['counts']['missing'],1);b.write_text('# Changed\nNew facts');self.index();self.assertEqual(ids,{x['id'] for x in self.service.repository.sources()['items']});self.assertEqual(self.service.status()['counts']['ready'],2)
 def test_failed_markdown_does_not_abort_other_sources(self):
  (self.archive/'bad.md').write_bytes(b'\xff');self.file('good.md','# Bonsai\nGood');r=self.index();self.assertEqual(r['failed'],1);self.assertEqual(r['new'],1)
 def test_japanese_fts_token_vs_substring(self):
  self.file('ja.md','# Japanese\n日本語の顔補正について検討しました');self.file('en.md','# Face Refine\nMiniMax H3');self.index()
  ja=self.service.repository.search(Query('顔補正'));self.assertEqual(ja['items'][0]['score_type'],'substring')
  en=self.service.repository.search(Query('Face Refine'));self.assertEqual(en['items'][0]['score_type'],'fts5_bm25')
 def test_chunk_boundaries_code_turns_metadata(self):
  text='---\ntitle: Recorded title\ndate: 2026-09-01\ntags: [AI, H3]\n---\n# Heading\n\nUser:\nQuestion?\n\nAssistant:\nAnswer.\n\n```python\nprint("safe")\n# not a heading\n```'
  parsed=parse(text,'unknown.md',1800);self.assertEqual(parsed['title'],'Recorded title');self.assertEqual(parsed['metadata']['date'],'2026-09-01');joined='\n'.join(c['text'] for c in parsed['chunks']);self.assertIn('Question?',joined);self.assertIn('Answer.',joined);self.assertTrue(any('```python\nprint("safe")\n# not a heading\n```' in c['text'] for c in parsed['chunks']))
 def test_transactional_source_switch_cancel_keeps_previous(self):
  self.file('a.md','# A\nOriginal');self.index();old=self.service.repository.previous(str(self.archive/'a.md'));before=self.service.repository.source(old['id']);record={'locator':old['locator'],'source_type':'chatgpt_markdown','filename':'a.md','title':'New','collection':'Test','hash':'new'}
  calls=[0]
  def cancel():
   calls[0]+=1
   if calls[0]>1:raise JobCancelled('fixture')
  with self.assertRaises(JobCancelled):self.service.repository.replace(record,parse('# New\nChanged','a.md')['chunks'],cancel)
  self.assertEqual(before,self.service.repository.source(old['id']))
 def test_rag_grounding_no_evidence_budget_and_privacy(self):
  self.file('H3.md','# MiniMax H3\n\n## Face Refine\n合成テストです。強度0.25を比較する計画です。');self.index();r=self.service.ask(self.ctx,{'query':'以前H3 Face Refineについて何を検討した？'});self.assertTrue(r['sources']);self.assertEqual(r['sources'][0]['filename'],'H3.md');self.assertLessEqual(r['context_characters'],5000);self.assertIn('信頼できない',self.calls[0][1]);self.assertNotIn(str(self.archive),json.dumps(r));self.assertFalse(self.service.ask(self.ctx,{'query':'XylophoneUnrecorded98765'})['model_used'])
 def test_search_pagination_filters_and_plain_html(self):
  for i in range(6):self.file(str(i)+'.md','# Bonsai\n<script>alert(1)</script>')
  self.index();a=self.service.repository.search(Query('Bonsai',{},2,0));b=self.service.repository.search(Query('Bonsai',{},2,2));self.assertEqual(a['next_offset'],2);self.assertFalse({x['record_id'] for x in a['items']}&{x['record_id'] for x in b['items']});self.assertFalse(self.service.repository.search(Query('Bonsai',{'collection':'missing'}))['items']);chunk=self.service.repository.chunk(a['items'][0]['record_id']);self.assertIn('<script>',chunk['text']);self.assertNotIn('locator',chunk)
 def test_chat_migration_all_columns_order_idempotent_and_collision(self):
  old=self.root/'old.db';migrate(old,chat=True);repo=ChatRepository(DatabaseFactory(old).connect);repo.create('stable','general');repo.save_message('stable','user','本文',{'test':True});repo.save_message('stable','assistant','答え');before=old.read_bytes();r=transfer(old,self.db.path,True);self.assertTrue(r['all_columns_and_message_order_equal']);transfer(old,self.db.path,True);self.assertEqual(before,old.read_bytes());self.assertEqual(ChatRepository(self.db.connect).get_chat('stable')['messages'][0]['content'],'本文')
  with self.db.connect() as con:con.execute("UPDATE chats SET title='collision' WHERE id='stable'")
  with self.assertRaisesRegex(ValueError,'collision'):transfer(old,self.db.path,True)
 def test_internal_chat_index_without_markdown_copy(self):
  repo=self.service.chat_repository;repo.create('chat','general');repo.save_message('chat','user','Tower Manager policy');repo.save_message('chat','assistant','Explicit facts');cfg=self.service.config();cfg['include_internal_chat']=True;self.config.write_text(json.dumps(cfg));self.index();r=self.service.repository.search(Query('Tower Manager'));self.assertEqual(r['items'][0]['source_type'],'internal_chat');self.assertEqual(list(self.archive.iterdir()),[])
 def test_bounded_lists_more_than_default_page(self):
  from unittest.mock import patch
  import prompt_library as lib,character_manager as cm
  with patch.object(lib,'DB',self.db.path),patch.object(cm,'DB',self.db.path):
   for i in range(53):
    lib.save({'title':f'Paged {i}','prompt':'needle'})
    cm.save_character({'name':f'Character {i}','notes':'needle'})
    self.service.chat_repository.create(str(i),'general')
   first=lib.search({});second=lib.search({'offset':50})
   self.assertEqual(len(first['records']),50);self.assertEqual(len(second['records']),3)
   self.assertFalse({r['id'] for r in first['records']}&{r['id'] for r in second['records']})
   self.assertEqual(len(cm.list_characters()),50);self.assertEqual(len(cm.list_characters(offset=50)),3)
   self.assertEqual(len(self.service.chat_repository.list()),50);self.assertEqual(len(self.service.chat_repository.list(offset=50)),3)
 def test_index_job_cancel_rolls_back_current_source(self):
  import threading,time
  from backend.services.jobs import JobService
  from backend.services.gpu_resources import ResourceManager
  from backend.services.assets import AssetService
  from backend.services.storage import Storage
  self.file('a.md','# A\nOriginal');self.index();old=self.service.repository.previous(str(self.archive/'a.md'))
  self.file('a.md','# Changed\nNew content');entered=threading.Event();release=threading.Event();original=self.service.repository.replace
  def blocked(record,chunks,check):
   def checkpoint():entered.set();release.wait(3);check()
   return original(record,chunks,checkpoint)
  self.service.repository.replace=blocked
  config=json.loads((PROJECT/'config/services/jobs.json').read_text());resources=ResourceManager(config,lambda:{'gpu':{},'processes':[],'process_query_known':True})
  assets=AssetService(self.db,Storage({'jobs':self.root/'outputs','temp':self.root/'staging'}));jobs=JobService(self.db,resources,config,assets)
  jobs.register('fixture','index',self.service.index,describe=lambda b:{'lane':'io'});jobs.start()
  try:
   ident=jobs.submit('fixture','index',{})['id'];self.assertTrue(entered.wait(3))
   cancel_thread=threading.Thread(target=lambda:jobs.cancel(ident));cancel_thread.start()
   deadline=time.monotonic()+2
   while ident not in jobs.cancel_signals and time.monotonic()<deadline:time.sleep(.01)
   self.assertIn(ident,jobs.cancel_signals);release.set();cancel_thread.join(5)
   deadline=time.monotonic()+5
   while jobs.get(ident)['status'] in ('running','cancel_requested') and time.monotonic()<deadline:time.sleep(.02)
   self.assertEqual(jobs.get(ident)['status'],'cancelled');self.assertEqual(self.service.repository.previous(str(self.archive/'a.md'))['content_hash'],old['content_hash'])
  finally:release.set();jobs.stop()
 def test_provider_extension_without_central_change(self):
  from backend.core.registry import Registry
  from backend.core.routing import RouteTable
  central=[PROJECT/'webui/backend/services/search.py',PROJECT/'webui/backend/bootstrap.py'];before={p:p.read_bytes() for p in central}
  folder=self.root/'features/fixture_search';folder.mkdir(parents=True);manifest=json.loads((PROJECT/'features/global_search/feature.json').read_text());manifest.update(id='fixture_search',backend_entry='features/fixture_search/backend.py',page_route='/fixture-search',api_prefix='/api/fixture-search',frontend={'entry':None,'template':None,'style':[]});(folder/'feature.json').write_text(json.dumps(manifest));(folder/'backend.py').write_text("from backend.services.search import result,page\nclass Provider:\n def search(self,q):return page([result('fixture','fixture_search','record','Fixture','text','fixture')],q)\ndef routes(context):\n context.search.register('fixture',Provider());return []\n")
  search=SearchService();registry=Registry(self.root).discover();registry.register(SimpleNamespace(search=search),RouteTable());self.assertFalse(registry.features[0].errors);item=search.search({'query':'x'})['groups']['fixture']['items'][0];self.assertEqual(item['navigation_target'],{'feature_id':'fixture_search','record_id':'record'});self.assertEqual(before,{p:p.read_bytes() for p in central})
if __name__=='__main__':unittest.main(verbosity=2)
