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
from features.anima_prompt.backend import config, variants
from features.anima_prompt.chat import ResponseContract, profile
from features.anima_prompt.prompt_state import prompt_diff, same_reference_option, reference_summary


class AnimaChatTests(TestCase):
    def test_delete_history_removes_messages_and_favorites_only_for_selected_anima_chat(self):
        normal = self.normal.create('general')['id']
        other = self.chat.create(ANIMA_PRESET)['id']
        repo = self.chat.repository
        repo.save_turn(self.id, '削除する会話', '回答', {})
        repo.save_turn(other, '残す会話', '回答', {})
        message_id = repo.get_chat(self.id)['messages'][-1]['id']
        repo.set_favorite(self.id, message_id, True)

        with self.assertRaises(ValueError):
            repo.delete_anima_chat(normal)
        repo.delete_anima_chat(self.id)

        self.assertEqual([chat['id'] for chat in repo.list()], [other])
        self.assertEqual(repo.favorites('', 0), [])
        self.assertEqual(self.normal.get(normal)['id'], normal)
        with self.connect() as con:
            self.assertEqual(con.execute('SELECT COUNT(*) FROM messages WHERE chat_id=?', (self.id,)).fetchone()[0], 0)

    def setUp(self):
        self.model_resolver = self.enterContext(patch('backend.services.anima_models.resolve',
            return_value=dict(id='approved-fixture', label='Approved fixture')))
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

    def send(self, text, reply, update, finish='stop', *, action=None, source=None, references=(),
             checkpoint=None, alternative=None, source_alternative=False, repaired=None,
             alternatives=None, repaired_reply=None):
        captured = []
        action = action or ('create' if update is not None else 'qa')
        if isinstance(update, dict) and set(update) >= {'positive', 'negative', 'constraints'}:
            update = dict({'caption': '', 'quality_mode': 'off', 'negative_mode': 'exact'}, **update)
        options = alternatives if alternatives is not None else (
            [alternative] if alternative else [{'tags': value, 'example': ''} for value in references])

        def endpoint(request, timeout):
            body = json.loads(request.data)
            if request.full_url.endswith('/tokenize'):
                prune = '古い会話' in body['content'] and '遠近法とは？' in body['content']
                return io.StringIO(json.dumps({'tokens': [0] * (7700 if prune else 10)}))
            captured.extend(body['messages'])
            repair_requested = 'Translate accidental Japanese' in body['messages'][0]['content']
            result = repaired if repair_requested and repaired is not None else update
            model_reply = repaired_reply if repair_requested and repaired_reply is not None else reply
            output = json.dumps(dict(reply=model_reply, prompt_update=result, action=action, references=options),
                                ensure_ascii=False)
            event = {'choices': [{'delta': {'content': output}, 'finish_reason': finish}]}
            return io.BytesIO(b'data: ' + json.dumps(event).encode() + b'\n')

        with patch('backend.services.chat.urllib.request.urlopen', side_effect=endpoint), \
                patch('backend.services.chat.metrics', return_value={}):
            response = self.chat.generate({'chat_id': self.id, 'content': text, 'source_message_id': source,
                                           'checkpoint': checkpoint, 'source_alternative': source_alternative,
                                           'dictionary_enabled': False})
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
        created, _ = self.send('画像のプロンプトを作って', '説明\n\n' + blocks + '\n\n' + example, None,
                               action='create', checkpoint='aesthetic')
        self.assertEqual(created['active_prompt']['positive'], positive)
        self.assertIn(negative, created['active_prompt']['negative'])
        self.assertEqual(created['messages'][-1]['content'], '説明\n\n' + example)

    def test_hybrid_caption_is_saved_in_the_same_copyable_positive(self):
        caption = 'An adult woman sits in a café. She looks at the viewer.'
        tags = '1girl, sitting, cafe'
        prompt = dict(positive=tags + '\n\n' + caption, caption=caption, negative='', constraints='')
        reply = f'説明\n\npositive: "{tags}"\n\ncaption: "{caption}"'
        created, _ = self.send('成人女性のプロンプトを作って', reply, prompt)
        self.assertEqual(created['active_prompt']['positive'], tags + '\n\n' + caption)
        self.assertNotIn('caption', created['active_prompt'])
        self.assertEqual(created['messages'][-1]['content'], '説明')

    def test_partial_edit_preserves_exact_unrelated_text_and_negative(self):
        original = dict(positive='1girl, from below, close-up, (coat:1.2), <lora:Example_1:0.8>\n\n'
                                 'The camera looks up. There is motion blur on her hair, with shallow depth of field.',
                        negative='extra fingers', constraints='Maintain the cafe and costume.')
        tags, caption = original['positive'].split('\n\n')
        created, _ = self.send('作って', '説明', dict(original, positive=tags, caption=caption))
        revised = dict(positive=tags.replace('from below', 'from above'),
                       caption=caption.replace('looks up', 'looks down'),
                       negative='', constraints='', quality_mode='inherit', negative_mode='inherit')
        edited, _ = self.send('カメラ角度だけ変更して', '変更しました。', revised, action='edit')
        expected = original['positive'].replace('from below', 'from above').replace('looks up', 'looks down')
        self.assertEqual(edited['active_prompt']['positive'], expected)
        self.assertEqual(edited['active_prompt']['negative'], original['negative'])
        self.assertEqual(edited['active_prompt']['constraints'], original['constraints'])
        msg = edited['messages'][-1]
        self.assertEqual(msg['meta']['source_prompt_message_id'], created['active_prompt']['message_id'])
        self.assertEqual(msg['prompt_diff'], {'positive': dict(
            added=['from above'], removed=['from below'], formatting_only=False,
            prose=[dict(before='The camera looks up.', after='The camera looks down.')])})
        with self.assertRaisesRegex(RuntimeError, '完全な更新結果'):
            self.send('角度だけもう一度変更', '不完全な更新', None, action='edit')
        self.assertEqual(self.chat.get(self.id), edited)
        diff = prompt_diff(dict(positive='a, b', negative=''), dict(positive='b,  a', negative=''))
        self.assertTrue(diff['positive']['formatting_only'])
        fragment = prompt_diff(dict(positive='1girl, eye level\n\nFacing the viewer, eye level', negative=''),
                               dict(positive='1girl, from above\n\nFacing the viewer, from above', negative=''),
                               'hybrid', 'hybrid')
        self.assertEqual(fragment['positive']['added'], ['from above'])
        self.assertEqual(fragment['positive']['prose'], [
            {'before': 'Facing the viewer, eye level', 'after': 'Facing the viewer, from above'}])

    def test_select_old_prompt_keeps_original_message_unchanged(self):
        fence = chr(96) * 3
        reply = (f'### Positive Prompt\n{fence}\n1girl, from below, close-up\n{fence}\n'
                 f'### Negative Prompt\n{fence}\nextra fingers\n{fence}')
        repo = self.chat.repository
        repo.save_turn(self.id, '旧バージョンで生成', reply, {})
        source = self.chat.get(self.id)['messages'][-1]['id']
        self.send('別のプロンプトを作って。Tags Only', '新規', dict(positive='city', negative='', constraints=''))
        revised = dict(positive='1girl, from above, close-up', negative='extra fingers', constraints='')
        restored, context = self.send('以前の構図のカメラだけ直して', '変更しました', revised, action='edit', source=source)
        self.assertIn('1girl, from below, close-up', context[0]['content'])
        self.assertEqual(restored['active_prompt']['positive'], '1girl, from above, close-up')
        self.assertEqual(restored['messages'][1]['meta'], {})
        self.assertEqual(restored['messages'][1]['content'], reply)
        with self.assertRaisesRegex(ValueError, '編集元'):
            self.send('角度だけ変えて', '不正な参照', revised, action='edit', source=source - 1)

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
        with self.assertRaisesRegex(RuntimeError, '完全な更新結果'):
            self.send('カメラを変更', '不正な応答', {'positive': 'damaged'})
        self.assertEqual(self.chat.get(self.id), qa)
        shown, _ = self.send('今のPromptを表示して', '現在のPromptです。', None, action='show')
        message = shown['messages'][-1]
        self.assertEqual(shown['active_prompt'], created['active_prompt'])
        self.assertEqual(message['shown_prompt'], prompt)
        self.assertNotIn('active_prompt', message['meta'])
        self.chat.repository.set_favorite(self.id, message['id'], True)
        self.assertEqual(self.chat.repository.favorites('café', 0)[0]['shown_prompt'], prompt)

    def test_checkpoint_defaults_match_creator_and_explicit_overrides_win(self):
        settings = config()
        scene = dict(tags=[dict(text='1girl', kind='count')], natural_language='An adult woman sits.',
                     negative_candidates=['extra fingers'])
        expected = variants(scene, settings['profiles'])
        model = dict(positive='1girl', caption=scene['natural_language'], negative='extra fingers',
                     constraints='', quality_mode='auto', negative_mode='auto')
        for checkpoint in settings['profiles']:
            with self.subTest(checkpoint=checkpoint):
                chat, _ = self.send('新しい画像', '説明', model, checkpoint=checkpoint)
                self.assertEqual(chat['checkpoint'], checkpoint)
                prompt = chat['active_prompt']
                creator = expected[checkpoint]['hybrid']
                tags, caption = creator['positive'].rsplit('\n\n', 1)
                self.assertEqual(prompt['positive'], ', '.join(line.rstrip(',') for line in tags.splitlines() if line) + '\n\n' + caption)
                self.assertEqual(prompt['negative'], creator['negative'].replace(',\n', ', '))
        chat, _ = self.send('品質とNegativeを指定', '説明', dict(model, positive='good quality, score_8, 1girl, GOOD QUALITY',
                                                             negative='text only', negative_mode='exact'), checkpoint='base')
        self.assertEqual(chat['active_prompt']['positive'].splitlines()[0], 'good quality, score_8, 1girl')
        self.assertEqual(chat['active_prompt']['negative'], 'text only')
        disabled, _ = self.send('デフォルトなし', '説明', dict(model, quality_mode='off', negative_mode='off'), checkpoint='base')
        self.assertTrue(disabled['active_prompt']['positive'].startswith('1girl\n\n'))
        self.assertEqual(disabled['active_prompt']['negative'], '')

    def test_reference_is_copyable_in_history_without_changing_active_prompt(self):
        created, _ = self.send('作って', '説明', dict(positive='1girl, cafe', negative='', constraints=''))
        examples = ['eye level, warm lighting', 'The viewer looks across the table.']
        # An inconsistent payload accompanying a reference action still cannot overwrite the saved prompt.
        reply = '例です。\n\nReference examples:\n' + '\n\n'.join(examples)
        suggested, _ = self.send('参考タグを出して', reply, {'positive': 'wrong'}, action='reference', references=examples)
        self.assertEqual(suggested['active_prompt'], created['active_prompt'])
        self.assertEqual(suggested['messages'][-1]['meta']['prompt_references'], examples)
        self.assertEqual(suggested['messages'][-1]['content'], '例です。')
        _, context = self.send('その意味は？', '意味を説明します。', None)
        self.assertIn(examples[0], context[-2]['content'])

    def test_recommended_full_prompt_advances_and_alternative_is_selectable(self):
        original = dict(positive='1 girl, white shirt, cafe', negative='', constraints='',
                        caption='An adult woman sits in a café.', quality_mode='auto', negative_mode='auto')
        main = dict(original, positive='1girl, white shirt, cafe, from above',
                    caption='An adult woman sits in a café, viewed from above.')
        alternate = dict(original, positive='1girl, white shirt, cafe, eye level',
                         caption='An adult woman sits in a café, viewed at eye level.')
        first, _ = self.send('白い服で作って', '新規', original)
        self.assertIn('1girl', first['active_prompt']['positive'])
        second, _ = self.send('視点の案は？', 'おすすめは上からです。', main, action='edit', alternative=alternate)
        msg = second['messages'][-1]
        self.assertEqual(second['active_prompt']['message_id'], msg['id'])
        self.assertIn('from above', second['active_prompt']['positive'])
        self.assertIn('score_7', msg['meta']['prompt_alternative']['positive'])
        self.assertEqual(msg['meta']['prompt_alternative']['negative'], first['active_prompt']['negative'])
        shown, _ = self.send('別案を表示', '別案です。', None, action='show', source=msg['id'], source_alternative=True)
        self.assertEqual(shown['messages'][-1]['shown_prompt'], msg['meta']['prompt_alternative'])
        self.chat.repository.set_favorite(self.id, shown['messages'][-1]['id'], True)
        self.assertEqual(self.chat.repository.favorites('eye level', 0)[0]['shown_prompt'], msg['meta']['prompt_alternative'])
        third, context = self.send('奥行きを足して', '前景を追加しました。',
                                   dict(main, positive=main['positive'] + ', foreground plant'), action='edit',
                                   alternative=dict(main, positive='from above, cafe, white shirt, 1girl, foreground plant'))
        self.assertIn('from above', context[0]['content'])
        self.assertNotIn('prompt_alternative', third['messages'][-1]['meta'])
        self.assertIn('foreground plant', third['active_prompt']['positive'])

    def test_retries_mixed_language_once_and_keeps_user_literals(self):
        initial = dict(positive='1girl, cafe', negative='', constraints='', caption='An adult woman sits.', quality_mode='off',
                       negative_mode='off')
        self.send('カフェで作って', '新規', initial)
        wrong = dict(initial, positive='1girl, cafe, first人称', caption='She is seen from 上から view.')
        right = dict(initial, positive='1girl, cafe, first-person view, <lora:花子:1>',
                     caption='The sign reads 喫茶店. She sits opposite the viewer.')
        edited, trace = self.send('一人称にして。看板には「喫茶店」と書いて。<lora:花子:1>', '修正しました。',
                                  wrong, action='edit', repaired=right)
        self.assertEqual(sum(message['role'] == 'system' for message in trace), 2)
        self.assertTrue(edited['messages'][-1]['meta']['prompt_language_retry'])
        self.assertIn('喫茶店', edited['active_prompt']['positive'])
        self.assertIn('<lora:花子:1>', edited['active_prompt']['positive'])
        with self.assertRaisesRegex(RuntimeError, '日本語が混入'):
            self.send('「上から」の角度に変更して', '修正', wrong, action='edit')
        self.assertEqual(self.chat.get(self.id), edited)

    def test_consultation_markdown_and_named_patterns_survive_next_turn(self):
        prompt = dict(positive='1girl, white shirt, cafe', negative='extra fingers', constraints='',
                      caption='An adult woman sits in a cafe.', quality_mode='auto', negative_mode='auto')
        fence = chr(96) * 3
        reply = ('候補 | 種類 | 効果\n--- | --- | ---\npov | タグ候補 | 視点\n\n'
                 '### パターンC・魚眼（比較用の部分Prompt）\n'
                 f'{fence}text\nfisheye lens, curved perspective\n{fence}\n\n' + '用途の説明。' * 160)
        created, _ = self.send('視点とレンズを比較して', reply, prompt)
        self.assertEqual(created['messages'][-1]['content'], reply)
        changed = dict(prompt, positive=prompt['positive'] + ', fisheye',
                       caption='An adult woman sits in a cafe, seen through a fisheye lens.')
        selected, context = self.send('パターンCを採用', '魚眼にしました。', changed, action='edit')
        self.assertIn(reply, [message['content'] for message in context])
        self.assertIn('fisheye', selected['active_prompt']['positive'])
        schema = ResponseContract.schema_for(None, '視点とレンズを比較して')
        self.assertGreater(schema['anyOf'][2]['properties']['reply']['maxLength'], 900)
        self.assertNotIn('minItems', schema['anyOf'][2]['properties']['references'])

    def test_partial_patterns_coexist_with_recommendation_and_complete_alternative(self):
        main = dict(positive='1girl, white shirt, cafe', negative='extra fingers', constraints='',
                    caption='An adult woman sits in a cafe.', quality_mode='auto', negative_mode='auto')
        alternative = dict(main, positive=main['positive'] + ', fisheye')
        snippets = [{'tags': 'wide angle', 'example': 'Straight lines remain straight.'},
                    {'tags': 'fisheye', 'example': 'The cafe windows curve outward.'}]
        created, _ = self.send('視点の制作相談', 'Aは自然な広角、Bは魚眼です。Aを推奨。', main,
                                alternatives=[*snippets, alternative])
        self.assertIn('active_prompt', created['messages'][-1]['meta'])
        self.assertEqual(len(created['messages'][-1]['meta']['prompt_references']), 2)
        self.assertIn('fisheye', created['messages'][-1]['meta']['prompt_alternative']['positive'])
        self.assertNotIn('wide angle', created['active_prompt']['positive'])
        _, context = self.send('前回Bを採用', '魚眼に変更。', alternative, action='edit')
        self.assertIn('The cafe windows curve outward.', context[-2]['content'])

    def test_named_comparison_keeps_effect_and_copyable_prompt_together_in_history(self):
        main = dict(positive='1girl, white clothes, cafe, foreground plant', negative='', constraints='',
                    caption='A woman sits in a cafe behind a foreground plant.',
                    quality_mode='auto', negative_mode='auto')
        patterns = [dict(name='前景・中景・背景', effect='前景の植物で奥行きを作る。',
                         tags='foreground plant, layered composition',
                         example='A plant in the foreground frames the woman in the cafe.'),
                    dict(name='収束する線', effect='橋の線で視線を導く。', tags='converging lines',
                         example='The bridge lines converge into the distance.')]
        created, _ = self.send('奥行きの方法を比較', '前景・中景・背景を推奨。', main, alternatives=patterns)
        meta = created['messages'][-1]['meta']
        self.assertEqual(meta['prompt_patterns'], patterns)
        self.assertIn(patterns[0]['tags'], meta['prompt_references'][0])
        self.assertNotIn(patterns[0]['effect'], meta['prompt_references'][0])
        _, context = self.send('前回の収束する線とは？', '線の説明です。', None)
        self.assertIn('"label": "B"', context[-2]['content'])
        self.assertIn('収束する線', context[-2]['content'])
        self.assertIn(patterns[1]['example'], context[-2]['content'])

    def test_duplicate_partial_patterns_keep_original_labels_and_history_aliases(self):
        main = dict(positive='stone bridge, foreground rocks', negative='', constraints='',
                    caption='Rocks frame the stone bridge.', quality_mode='auto', negative_mode='auto')
        patterns = [dict(name='前景の岩', effect='手前の岩で奥行きを示す。',
                         tags='foreground rocks, stone bridge', example='Rocks frame the stone bridge.'),
                    dict(name='岩のフレーム', effect='手前の岩で奥行きを示す。',
                         tags=' STONE BRIDGE,   foreground rocks ', example=' Rocks  frame the stone bridge. '),
                    dict(name='遠景の岩', effect='遠くの岩でスケールを示す。',
                         tags='distant rocks, stone bridge', example='Distant rocks stand beyond the stone bridge.')]
        created, _ = self.send('石橋の奥行きを比較', '前景の岩を推奨します。', main, alternatives=patterns)
        message = created['messages'][-1]
        self.assertEqual(message['meta']['prompt_reference_labels'], ['A', 'C'])
        self.assertEqual(message['meta']['prompt_patterns'], [patterns[0], patterns[2]])
        self.assertEqual(len(message['meta']['prompt_references']), 2)
        self.assertIn('B（岩のフレーム）はA（前景の岩）', message['content'])
        self.chat.repository.set_favorite(self.id, message['id'], True)
        favorite = self.chat.repository.favorites('', 0)[0]
        self.assertEqual(favorite['meta']['prompt_reference_labels'], ['A', 'C'])
        restored = self.chat.get(self.id)['messages'][-1]['meta']
        for field in ('prompt_patterns', 'prompt_references', 'prompt_reference_labels'):
            self.assertEqual(restored[field], message['meta'][field])
        changed = dict(main, positive=patterns[2]['tags'], caption=patterns[2]['example'])
        _, context = self.send('前回Cを採用して', '遠景の岩に変更しました。', changed, action='edit')
        self.assertIn('"label": "C"', context[-2]['content'])
        self.assertIn(patterns[2]['example'], context[-2]['content'])
        self.assertIn('B（岩のフレーム）はA（前景の岩）', context[-2]['content'])

    def test_identical_partial_patterns_do_not_inflate_single_choice(self):
        snippet = dict(tags='window light, soft shadows', example='Soft daylight falls across her face.')
        patterns = [dict(snippet, name=name, effect='柔らかい自然光。') for name in ('窓光', '自然光', '昼光')]
        chat, _ = self.send('タグだけ比較', '窓光が適しています。', None,
                            action='reference', alternatives=patterns)
        self.assertEqual(len(chat['messages'][-1]['meta']['prompt_references']), 1)
        self.assertEqual(chat['messages'][-1]['meta']['prompt_reference_labels'], ['A'])
        self.assertIsNone(chat['active_prompt'])

    def test_meaningful_partial_prompt_differences_are_not_deduplicated(self):
        for left, right in [
            ({'tags': 'low angle', 'example': 'The camera looks up.'},
             {'tags': 'high angle', 'example': 'The camera looks down.'}),
            ({'tags': 'window light', 'example': 'The lamp is on.'},
             {'tags': 'window light', 'example': 'The lamp is not on.'}),
            ({'tags': '(soft light:1.1)', 'example': ''}, {'tags': '(soft light:1.2)', 'example': ''}),
            ({'tags': '', 'example': 'The viewer stands left of the subject.'},
             {'tags': '', 'example': 'The viewer stands right of the subject.'}),
        ]:
            with self.subTest(left=left, right=right):
                self.assertFalse(same_reference_option(left, right))

    def test_reply_removes_only_verbatim_candidate_descriptions_kept_in_table(self):
        main = dict(positive='watercolor, river', negative='', constraints='', caption='A river in watercolor.',
                    quality_mode='auto', negative_mode='auto')
        patterns = [dict(name='にじみ', effect='色が混ざり、輪郭が柔らかくなります。',
                         tags='wet on wet', example='Wet washes soften the river.'),
                    dict(name='紙の粒感', effect='紙の質感と素朴さを強調します。',
                         tags='paper texture', example='The paper grain remains visible.')]
        reply = ('水彩画の相談です。\n\n1. **にじみ**：色が混ざり、輪郭が柔らかくなります。\n'
                 '2. **紙の粒感**：紙の質感と素朴さを強調します。\n\n'
                 'にじみを推奨します。川の流れを柔らかく表せるためです。\n'
                 '注意：人物の輪郭を保つ場合は紙の粒感も役立ちます。\n'
                 'にじみ：独自の補足説明は残します。')
        chat, _ = self.send('水彩画の表現を比較', reply, main, alternatives=patterns)
        message = chat['messages'][-1]
        self.assertEqual(message['meta']['prompt_patterns'], patterns)
        self.assertNotIn('1. **にじみ**', message['content'])
        self.assertNotIn('2. **紙の粒感**', message['content'])
        self.assertIn('にじみを推奨します。', message['content'])
        self.assertIn('注意：人物の輪郭', message['content'])
        self.assertIn('独自の補足説明は残します。', message['content'])
        fence = chr(96) * 3
        copyable = f'{fence}text\nPaper: The grain remains visible.\n{fence}'
        self.assertEqual(reference_summary(copyable, [dict(name='Paper', effect='The grain remains visible.')]), copyable)

    def test_two_complete_alternatives_restore_edit_show_and_favorite_independently(self):
        main = dict(positive='1girl, white shirt, cafe', negative='extra fingers', constraints='',
                    caption='An adult woman sits in a cafe.', quality_mode='auto', negative_mode='auto')
        options = [dict(main, positive=main['positive'] + ', ' + lens,
                        caption=main['caption'] + ' Seen through a ' + lens + '.')
                   for lens in ('wide angle', 'fisheye')]
        created, _ = self.send('独立した完成案を3案', '推奨案と別案1・2です。', main, alternatives=[main, *options])
        message = created['messages'][-1]
        selected = message['meta']['prompt_alternatives'][1]['prompt']
        self.assertEqual(len(message['meta']['prompt_alternatives']), 2)
        self.assertEqual(message['meta']['prompt_alternative'], message['meta']['prompt_alternatives'][0]['prompt'])
        shown, context = self.send('別案2をそのまま表示', '別案2です。', None, action='show',
                                   source=message['id'], source_alternative=2)
        self.assertIn('fisheye', context[-2]['content'])
        self.assertEqual(shown['messages'][-1]['shown_prompt'], selected)
        self.chat.repository.set_favorite(self.id, shown['messages'][-1]['id'], True)
        self.assertEqual(self.chat.repository.favorites('fisheye', 0)[0]['shown_prompt'], selected)
        changed = dict(options[1], positive=options[1]['positive'] + ', sunset',
                       caption=options[1]['caption'] + ' Warm sunset light.',
                       quality_mode='inherit', negative_mode='inherit')
        edited, _ = self.send('夕暮れにして', '夕暮れを追加。', changed, action='edit',
                               source=message['id'], source_alternative=2)
        self.assertEqual(edited['active_prompt']['negative'], selected['negative'])
        self.assertEqual(edited['messages'][-1]['prompt_diff']['positive']['added'], ['sunset'])
        with self.assertRaisesRegex(ValueError, '別案'):
            self.send('不正な選択', '', None, source=message['id'], source_alternative=4)

    def test_copyable_consultation_blocks_use_language_retry_without_losing_active(self):
        prompt = dict(positive='1girl, cafe', negative='', constraints='', caption='An adult woman sits.',
                      quality_mode='auto', negative_mode='auto')
        created, _ = self.send('作って', '新規', prompt)
        fence = chr(96) * 3
        wrong = f'候補です。\n{fence}text\n魚眼 lens\n{fence}'
        right = f'魚眼の部分Promptです。\n{fence}text\nfisheye lens\n{fence}'
        fixed, trace = self.send('タグだけ教えて', wrong, None, action='reference',
                                 references=['fisheye'], repaired_reply=right)
        self.assertTrue(fixed['messages'][-1]['meta']['prompt_language_retry'])
        self.assertEqual(fixed['active_prompt'], created['active_prompt'])
        self.assertEqual(sum(message['role'] == 'system' for message in trace), 2)
        self.assertIn(right, fixed['messages'][-1]['content'])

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

    def test_normal_chat_keeps_its_unstructured_request_and_history(self):
        ident = self.normal.create('general')['id']
        captured = []
        def endpoint(request, timeout):
            body = json.loads(request.data)
            if request.full_url.endswith('/tokenize'):
                return io.StringIO(json.dumps({'tokens': [0] * 10}))
            captured.append(body)
            event = {'choices': [{'delta': {'content': '通常Chatの回答'}, 'finish_reason': 'stop'}]}
            return io.BytesIO(b'data: ' + json.dumps(event).encode() + b'\n')
        with patch('backend.services.chat.urllib.request.urlopen', side_effect=endpoint), \
                patch('backend.services.chat.metrics', return_value={}):
            response = self.normal.generate({'chat_id': ident, 'content': 'こんにちは'})
        self.model_resolver.assert_not_called()
        self.assertNotIn('model_id', self.normal.runtime.lease.call_args.kwargs)
        self.assertNotIn('response_format', captured[0])
        self.assertEqual(captured[0]['max_tokens'], 512)
        self.assertEqual(captured[0]['presence_penalty'], 1.5)
        self.assertEqual(response['answer'], '通常Chatの回答')
        self.assertEqual([m['role'] for m in response['chat']['messages']], ['user', 'assistant'])
        self.assertEqual(self.chat.repository.list(), [])

    def test_anima_default_selection_uses_lease_and_saves_provenance(self):
        chat, _ = self.send('相談', '説明', None)
        self.model_resolver.assert_called_once_with(None, verify=True)
        self.assertEqual(self.chat.runtime.lease.call_args.kwargs['model_id'], 'approved-fixture')
        self.assertEqual(chat['messages'][-1]['meta']['llm_model_id'], 'approved-fixture')
