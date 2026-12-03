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

    def send(self, text, reply, update, finish='stop', show_active=False):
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
            response = self.chat.generate({'chat_id': self.id, 'content': text})
        return response['chat'], captured

    def test_active_prompt_survives_history_trimming_and_failed_response(self):
        prompt = dict(positive='woman in a café, reaching forward', negative='blur', constraints='衣装を維持')
        created, _ = self.send('古い会話', '構図の説明', prompt)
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
        created, _ = self.send('魚眼レンズの説明を含めて', '構図の説明', prompt)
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
