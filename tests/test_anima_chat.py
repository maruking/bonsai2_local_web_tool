import io
import json
import sys
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from data_fixture import PROJECT, migrate

sys.path.insert(0, str(PROJECT))
from backend.repositories.chat import ANIMA_PRESET, ChatRepository
from backend.services.chat import ChatService
from backend.services.database import DatabaseFactory
from features.anima_prompt.chat import ResponseContract, profile
from features.anima_prompt.prompt_state import prompt_diff


class AnimaChatTests(TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        path = Path(folder) / 'workbench.db'
        migrate(path)
        self.connect = DatabaseFactory(path).connect
        runtime = Mock()
        runtime.lease.side_effect = lambda **opts: nullcontext({'startup': False})
        settings = dict(max_input_characters=6000, max_history_messages=10, max_history_characters=10000,
                        inference_url='http://127.0.0.1:8080/v1/chat/completions', model='bonsai2-27b')
        self.normal = ChatService(ChatRepository(self.connect), runtime, lambda: settings,
                                  lambda: {'general': dict(profile(), max_tokens=512)}, lambda: {})
        self.chat = self.normal.for_anima(profile, ResponseContract)
        self.id = self.chat.create(ANIMA_PRESET)['id']

    def send(self, text, reply, update, finish='stop', show_active=False, source=None):
        captured = []

        def endpoint(request, timeout):
            body = json.loads(request.data)
            if request.full_url.endswith('/tokenize'):
                prune = '古い会話' in body['content'] and '遠近法とは？' in body['content']
                return io.StringIO(json.dumps({'tokens': [0] * (7700 if prune else 10)}))
            captured.extend(body['messages'])
            output = json.dumps({'reply': reply, 'prompt_update': update, 'show_active': show_active}, ensure_ascii=False)
            event = {'choices': [{'delta': {'content': output}, 'finish_reason': finish}]}
            return io.BytesIO(b'data: ' + json.dumps(event).encode() + b'\n')

        with patch('backend.services.chat.urllib.request.urlopen', side_effect=endpoint), \
                patch('backend.services.chat.metrics', return_value={}):
            response = self.chat.generate({'chat_id': self.id, 'content': text, 'source_message_id': source})
        return response['chat'], captured

    def test_full_reply_blocks_are_saved_once_only_on_explicit_creation(self):
        fence = chr(96) * 3
        positive = '1girl, sitting, close-up\n\nAn adult woman sits in a café.'
        negative = 'extra fingers'
        blocks = (f'**Positive Prompt**\n{fence}text\n{positive}\n{fence}\n'
                  f'**Negative Prompt**\n{fence}text\n{negative}\n{fence}')
        example = f'{fence}text\nsitting\n{fence}'
        qa, _ = self.send('例の意味は？', blocks, None)
        self.assertIsNone(qa['active_prompt'])
        self.assertIn('recoverable_prompt', qa['messages'][-1])
        created, _ = self.send('画像のプロンプトを作って', '説明\n\n' + blocks + '\n\n' + example, None)
        self.assertEqual(created['active_prompt']['positive'], positive)
        self.assertEqual(created['active_prompt']['negative'], negative)
        self.assertEqual(created['messages'][-1]['content'], '説明\n\n' + example)

    def test_hybrid_caption_is_saved_in_the_same_copyable_positive(self):
        caption = 'An adult woman sits in a café. She looks at the viewer.'
        prompt = dict(positive='1girl, sitting, cafe', caption=caption, negative='', constraints='')
        reply = f'説明\n\npositive: "{prompt["positive"]}"\n\ncaption: "{caption}"'
        created, _ = self.send('成人女性のプロンプトを作って', reply, prompt)
        self.assertEqual(created['active_prompt']['positive'], prompt['positive'] + '\n\n' + caption)
        self.assertNotIn('caption', created['active_prompt'])
        self.assertEqual(created['messages'][-1]['content'], '説明')

    def test_partial_edit_preserves_exact_unrelated_text_and_negative(self):
        original = dict(positive='1girl, from below, close-up, (coat:1.2), <lora:Example_1:0.8>\n\n'
                                 'The camera looks up. There is motion blur on her hair, with shallow depth of field.',
                        negative='extra fingers', constraints='Maintain the cafe and costume.')
        tags, caption = original['positive'].split('\n\n')
        created, _ = self.send('作って', '説明', dict(original, positive=tags, caption=caption))
        edits = {'edits': [dict(field='positive', before='from below', after='from above'),
                           dict(field='positive', before='looks up', after='looks down')]}
        edited, _ = self.send('カメラ角度だけ変更して', '変更しました。', edits)
        expected = original['positive'].replace('from below', 'from above').replace('looks up', 'looks down')
        self.assertEqual(edited['active_prompt']['positive'], expected)
        self.assertEqual(edited['active_prompt']['negative'], original['negative'])
        self.assertEqual(edited['active_prompt']['constraints'], original['constraints'])
        msg = edited['messages'][-1]
        self.assertEqual(msg['meta']['source_prompt_message_id'], created['active_prompt']['message_id'])
        self.assertEqual(msg['prompt_diff'], {'positive': dict(
            added=['from above'], removed=['from below'], formatting_only=False,
            prose=[dict(before='The camera looks up.', after='The camera looks down.')])})
        with self.assertRaises(RuntimeError):
            self.send('角度だけもう一度変更', '再生成', original)
        with self.assertRaises(RuntimeError):
            self.send('角度だけもう一度変更', '不一致', edits)
        with self.assertRaises(RuntimeError):
            self.send('新しい帽子を追加して', '無関係な再生成', original)
        self.assertEqual(self.chat.get(self.id), edited)
        diff = prompt_diff(dict(positive='a, b', negative=''), dict(positive='b,  a', negative=''))
        self.assertTrue(diff['positive']['formatting_only'])

    def test_select_old_prompt_keeps_original_message_unchanged(self):
        fence = chr(96) * 3
        reply = (f'### Positive Prompt\n{fence}\n1girl, from below, close-up\n{fence}\n'
                 f'### Negative Prompt\n{fence}\nextra fingers\n{fence}')
        repo = self.chat.repository
        repo.save_turn(self.id, '旧バージョンで生成', reply, {})
        source = self.chat.get(self.id)['messages'][-1]['id']
        self.send('別のプロンプトを作って。Tags Only', '新規', dict(positive='city', negative='', constraints=''))
        edits = {'edits': [dict(field='positive', before='from below', after='from above')]}
        restored, context = self.send('以前の構図のカメラだけ直して', '変更しました', edits, source=source)
        self.assertIn('1girl, from below, close-up', context[0]['content'])
        self.assertEqual(restored['active_prompt']['positive'], '1girl, from above, close-up')
        self.assertEqual(restored['messages'][1]['meta'], {})
        self.assertEqual(restored['messages'][1]['content'], reply)
        with self.assertRaisesRegex(ValueError, '編集元'):
            self.send('角度だけ変えて', '不正な参照', edits, source=source - 1)

    def test_active_prompt_survives_history_trimming_and_failed_response(self):
        prompt = dict(positive='woman in a café, reaching forward', negative='blur', constraints='衣装を維持')
        created, _ = self.send('古い会話。Tags Only', '構図の説明', prompt)
        qa, context = self.send('遠近法とは？', '用語の説明', None)
        self.assertEqual(qa['active_prompt'], created['active_prompt'])
        self.assertEqual([message['role'] for message in context], ['system', 'user'])
        self.assertIn(prompt['positive'], context[0]['content'])
        self.assertIn(prompt['constraints'], context[0]['content'])
        with self.assertRaisesRegex(RuntimeError, '回答を確認できません'):
            self.send('カメラを変更', '不完全な応答', dict(prompt, positive='damaged'), finish='length')
        with self.assertRaisesRegex(RuntimeError, '回答を確認できません'):
            self.send('カメラを変更', '不正な応答', {'positive': 'damaged'})
        self.assertEqual(self.chat.get(self.id), qa)
        shown, _ = self.send('今のPromptを表示して', '現在のPromptです。', None, show_active=True)
        message = shown['messages'][-1]
        self.assertEqual(shown['active_prompt'], created['active_prompt'])
        self.assertEqual(message['shown_prompt'], prompt)
        self.assertNotIn('active_prompt', message['meta'])
        self.chat.repository.set_favorite(self.id, message['id'], True)
        self.assertEqual(self.chat.repository.favorites('café', 0)[0]['shown_prompt'], prompt)

    def test_history_hides_empty_chats_until_a_reply_is_saved(self):
        normal_id = self.normal.create('general')['id']
        other_empty = self.chat.create(ANIMA_PRESET)['id']
        self.assertEqual(self.chat.repository.list(), [])
        self.assertEqual(self.chat.repository.list(query='新しい会話'), [])
        with self.assertRaises(RuntimeError):
            self.send('最初の依頼', '途中までの回答', None, finish='length')
        self.assertEqual(self.chat.repository.list(), [])
        self.assertEqual(self.chat.get(other_empty)['messages'], [])
        self.send('最初の依頼', '回答', None)
        self.assertEqual([row['id'] for row in self.chat.repository.list()], [self.id])
        self.assertEqual([row['id'] for row in self.normal.list()], [normal_id])

    def test_search_favorites_reload_and_normal_chat_isolation(self):
        normal_id = self.normal.create('general')['id']
        prompt = dict(positive='Fisheye Perspective', negative='', constraints='背景の維持')
        created, _ = self.send('魚眼レンズの説明を含めて。Tags Only', '構図の説明', prompt)
        message_id = created['active_prompt']['message_id']
        repo = self.chat.repository
        repo.set_favorite(self.id, message_id, True)
        reopened = self.normal.for_anima(profile, ResponseContract)
        for query in ('FISHEYE', '魚眼'):
            self.assertEqual(reopened.repository.list(query=query)[0]['id'], self.id)
            favorites = reopened.repository.favorites(query, 0)
            self.assertEqual([entry['message_id'] for entry in favorites], [message_id])
            self.assertEqual(favorites[0]['meta']['active_prompt'], prompt)
        self.assertEqual(reopened.get(self.id)['active_prompt'], created['active_prompt'])
        self.assertEqual([chat['id'] for chat in self.normal.list()], [normal_id])
        self.assertEqual([chat['id'] for chat in self.normal.repository.index_page()], [normal_id])
        with self.assertRaisesRegex(ValueError, 'Chat not found'):
            self.normal.get(self.id)
        with self.assertRaisesRegex(ValueError, 'Chat not found'):
            reopened.get(normal_id)
        with self.assertRaisesRegex(ValueError, '回答が見つかりません'):
            repo.set_favorite(self.id, created['messages'][0]['id'], True)
        repo.set_favorite(self.id, message_id, False)
        self.assertEqual(reopened.repository.favorites('', 0), [])
