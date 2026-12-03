import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from data_fixture import PROJECT
from backend.services.tag_dictionary import TagDictionary, build_dictionary, search_key
from backend.services.prompt_tags import anima_tag
import sys
sys.path.insert(0,str(PROJECT))
from features.anima_prompt.chat import ResponseContract


class DictionaryTests(TestCase):
    def setUp(self):
        self.home=Path(self.enterContext(TemporaryDirectory()))
        self.files=[]
        def source(site,kind,rows):
            file=self.home/(site+'-'+kind+'.csv')
            with file.open('w',encoding='utf-8',newline='') as out:csv.writer(out).writerows(rows)
            self.files.append(dict(source=site,format=kind,path=str(file),url='https://example.test/'+file.name,revision='test',license='fixture'))
        source('danbooru','tags',[['name','category','post_count'],['wide_angle','0',100],['from_above','0',80],['test_artist','1',30],['test_character','4',20],['test_series','3',10],['tagu','1',999],['nature','0',999]])
        source('gelbooru','tags',[['name','type','count'],['wide_angle','general',60],['test_artist','artist',10]])
        source('danbooru','aliases',[['alias','tag'],['wideangle','wide_angle']])
        source('danbooru','japanese',[['wide angle',0,100,'','広角;ワイドレンズ'],['from above',0,80,'','俯瞰;上から'],['test character',4,20,'','テスト人物'],['test series',3,10,'','テスト作品'],['tagu',1,999,'','タグ'],['nature',0,999,'','自然']])
        self.info=build_dictionary(self.home,self.files)
        self.dictionary=TagDictionary(self.home)

    def test_source_category_alias_unicode_and_japanese(self):
        rows=self.dictionary.search('ＷＩＤＥ　ＡＮＧＬＥ')['items']
        self.assertEqual({row['source'] for row in rows},{'danbooru','gelbooru'})
        self.assertEqual(self.dictionary.search('wideangle')['items'][0]['match_rank'],1)
        self.assertEqual(self.dictionary.search('広角')['items'][0]['name'],'wide_angle')
        self.assertEqual(self.dictionary.search('ワイド')['items'][0]['name'],'wide_angle')
        self.assertEqual(self.dictionary.search('test',source='gelbooru',category='artist')['total'],1)
        self.assertEqual(self.dictionary.search('テスト作品',category='copyright')['total'],1)
        self.assertEqual(self.dictionary.search('角')['items'][0]['name'],'wide_angle')
        related=self.dictionary.related('成人を上からワイドレンズで描くタグを教えて')
        self.assertEqual({r['name'] for r in related},{'wide_angle','from_above'})
        self.assertEqual(self.dictionary.related('タグと自然文を教えて'),[])
        self.assertEqual(self.dictionary.related('自然')[0]['name'],'nature')
        self.assertEqual(search_key('Ａ_B'),'a b')

    def test_verification_does_not_modify_or_reject_unknown_or_literals(self):
        text='wideangle, wide angle, invented expression, (wide_angle:1.2), <lora:My_Trigger:0.8>'
        checks=self.dictionary.verify(text)
        self.assertEqual([r['status'] for r in checks],['Alias一致','辞書確認済み','未照合','未照合','未照合'])
        self.assertEqual(self.dictionary.verify('A beautiful wide valley.',natural=True)[0]['status'],'自然言語')
        self.assertEqual(text,'wideangle, wide angle, invented expression, (wide_angle:1.2), <lora:My_Trigger:0.8>')
        self.assertEqual(anima_tag('test_artist','artist'),'@test artist')
        self.assertEqual(anima_tag('score_9'),'score_9')
        self.assertEqual(anima_tag('<lora:My_Trigger:0.8>'),'<lora:My_Trigger:0.8>')

    def test_gelbooru_spelling_requires_explicit_alias_and_matching_category(self):
        file=self.home/'gelbooru-aliases.csv'
        file.write_text('alias,tag\nfrom_above,wide_angle\ntest_series,test_artist\n',encoding='utf-8')
        build_dictionary(self.home,[*self.files,dict(self.files[2],source='gelbooru',format='aliases',path=str(file))])
        item=self.dictionary.search('from above',source='danbooru')['items'][0]
        self.assertEqual(item['name'],'from_above')
        self.assertEqual(item['anima_name'],'wide angle')
        self.assertEqual(item['anima_basis']['source'],'gelbooru')
        self.assertEqual(self.dictionary.search('test series',source='danbooru')['items'][0]['anima_name'],'test series')

    def test_failed_update_retains_searchable_published_version(self):
        original=(self.home/'current.json').read_bytes()
        file=self.home/'bad.csv';file.write_text('wrong,header\nvalue,data\n',encoding='utf-8')
        with self.assertRaises(ValueError):
            build_dictionary(self.home,[dict(self.files[0],path=str(file))])
        self.assertEqual((self.home/'current.json').read_bytes(),original)
        self.assertEqual(self.dictionary.search('広角')['total'],1)

    def test_wd14_rating_and_anima_membership_are_separate_from_booru(self):
        wd=self.home/'wd.csv';wd.write_text('name,category,count\nwd_only,9,10\n',encoding='utf-8')
        card=self.home/'card.txt';card.write_text('Score tags are the only tags that use underscores',encoding='utf-8')
        build_dictionary(self.home,[*self.files,dict(self.files[0],source='wd14_eva02',format='wd14',path=str(wd)),
                                    dict(self.files[0],source='anima',format='anima',path=str(card))])
        self.assertEqual(self.dictionary.search('wd only')['items'][0]['category'],'rating')
        self.assertEqual(self.dictionary.verify('wd only')[0]['status'],'WD14認識対象')
        self.assertEqual(self.dictionary.verify('score_7')[0]['status'],'Anima固有タグ')

    def test_evidence_bounded_and_off_has_no_lookup(self):
        counter=lambda messages:len(messages[0]['content'])
        with patch('backend.services.tag_dictionary.TagDictionary',return_value=self.dictionary):
            messages,meta=ResponseContract.dictionary_context({'content':'上からワイドレンズで描く'},counter)
            self.assertLessEqual(meta['tokens'],800)
            self.assertLessEqual(len(meta['evidence']),25)
            self.assertEqual(messages[0]['role'],'user')
            self.assertNotIn('test artist',messages[0]['content'])
            sample=self.dictionary.search('wide angle',source='danbooru')['items'][0]
            with patch.object(self.dictionary,'related',return_value=[dict(sample,japanese=['長い翻訳'*50]) for _ in range(25)]):
                _,limited=ResponseContract.dictionary_context({'content':'上からワイドレンズで描く'},counter)
                self.assertLessEqual(limited['tokens'],800)
                self.assertLess(len(limited['evidence']),25)
        with patch('backend.services.tag_dictionary.TagDictionary',side_effect=AssertionError('OFF queried dictionary')):
            self.assertEqual(ResponseContract.dictionary_context({'dictionary_enabled':False},counter),([],{}))
