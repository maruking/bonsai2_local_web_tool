import csv,io,json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from data_fixture import PROJECT
from backend.services.tag_dictionary import TagDictionary,build_dictionary
from backend.services.tag_wiki import build_wiki
from backend.services.tag_search import semantic_search,select_matches,resolve_plan

class SemanticSearchTests(TestCase):
    def setUp(self):
        self.home=Path(self.enterContext(TemporaryDirectory()))
        def file(name,rows):
            path=self.home/name
            with path.open('w',encoding='utf-8',newline='') as f:csv.writer(f).writerows(rows)
            return path
        tags=file('tags.csv',[['name','category','post_count'],['folded_wings',0,100],['paper_hat',0,200],['obsolete_wings',0,0],['cardboard_box',0,300]])
        aliases=file('aliases.csv',[['alias','tag'],['danbooru','cardboard_box']])
        source=dict(source='danbooru',url='https://example.test/tags',revision='test',license='fixture')
        build_dictionary(self.home,[dict(source,format='tags',path=str(tags)),dict(source,format='aliases',path=str(aliases))])
        wiki=file('wiki.csv',[['title','body','other_names'],['folded_wings','Wings folded forward over the back.','["折り畳み翼"]'],['paper_hat','A hat made of paper.','["紙帽子"]']])
        build_wiki(self.home,dict(source,path=str(wiki)))
        self.dictionary=TagDictionary(self.home)
        self.cfg=dict(inference_url='http://127.0.0.1:8080/v1/chat/completions',model='bonsai2-27b')

    def test_cpu_is_literal_not_a_hidden_semantic_or_service_name_search(self):
        self.assertEqual(self.dictionary.search('Danbooru Gelbooruで折り畳み翼の意味を教えてください')['items'],[])
        self.assertEqual(self.dictionary.search('danbooru')['items'][0]['name'],'cardboard_box')
        self.assertEqual(self.dictionary.search('折り畳み翼')['items'][0]['name'],'folded_wings')
        self.assertEqual(self.dictionary.lookup('obsolete_wings'),[])

    def test_model_proposals_need_membership_and_definition_selection(self):
        captured=[]
        def endpoint(request,timeout):
            body=json.loads(request.data)
            if request.full_url.endswith('/tokenize'):return io.StringIO('{"tokens":[0]}')
            captured.append(body)
            stage=body['response_format']['json_schema']['name']
            if stage=='tag_search_plan':
                value=dict(description='Wings folded forward over the back.',concepts=[dict(label='折り畳み翼',description='Wings folded forward over the back.',terms=['invented wing shape','folded wings'])])
            else:
                candidates=json.loads(body['messages'][1]['content'])['candidates']
                index=next(c['index'] for c in candidates if c['tag']=='folded_wings')
                value=dict(selected=[dict(index=index,reason='定義が翼の折り方に一致する')])
            event=dict(choices=[dict(delta=dict(content=json.dumps(value)),finish_reason='stop')],usage=dict(prompt_tokens=100,completion_tokens=20,total_tokens=120))
            return io.BytesIO(b'data: '+json.dumps(event).encode()+b'\n')
        with patch('backend.services.tag_search.urllib.request.urlopen',side_effect=endpoint):
            result=semantic_search('折り畳み翼を探して',self.cfg,dictionary=self.dictionary)
        self.assertEqual([r['name'] for r in result['items']],['folded_wings'])
        self.assertIn('invented wing shape',result['unmatched'])
        self.assertEqual(result['search']['inference_requests'],2)
        self.assertEqual(result['search']['usage']['total_tokens'],240)
        self.assertEqual(result['items'][0]['matched_sources'],['danbooru'])
        for body in captured:
            self.assertEqual(body['max_tokens'],2000)
            self.assertEqual((body['temperature'],body['top_p'],body['top_k'],body['presence_penalty']),(.35,.9,20,0))

    def test_selector_cannot_invent_a_dictionary_result(self):
        with patch('backend.services.tag_search.token_count',return_value=20),patch('backend.services.tag_search.complete_json',return_value=({'selected':[{'index':99,'reason':'fake'}]},{})):
            with self.assertRaisesRegex(RuntimeError,'辞書外'):
                select_matches('折り畳み翼',[dict(name='folded_wings',japanese=[],definition='Folded wings.')],self.cfg,lambda:None)

    def test_failed_wiki_update_keeps_published_index(self):
        original=(self.home/'wiki-current.json').read_bytes()
        bad=self.home/'bad.csv';bad.write_text('wrong,header\nx,y\n',encoding='utf-8')
        with self.assertRaises(ValueError):build_wiki(self.home,dict(path=str(bad)))
        self.assertEqual((self.home/'wiki-current.json').read_bytes(),original)
        self.assertEqual(self.dictionary.search('折り畳み翼')['items'][0]['name'],'folded_wings')

    def test_explicit_japanese_list_is_not_lost_to_ai_paraphrase(self):
        meta=dict(description='random shape',usage={},inference_seconds=0,finish_reason='stop')
        with patch('backend.services.tag_search.plan_query',return_value=([],meta)),patch('backend.services.tag_search.select_matches',return_value=([],None)):
            result=semantic_search('折り畳み翼、紙帽子の違いを教えて',self.cfg,dictionary=self.dictionary)
        self.assertEqual([r['name'] for r in result['items']],['folded_wings','paper_hat'])
