import json
import sys
from unittest import TestCase
from unittest.mock import Mock, patch

from data_fixture import PROJECT
sys.path.insert(0, str(PROJECT))
from features.anima_prompt import backend


def score(tag, kind, accepted=True):
    return dict(tag=tag, kind=kind, confidence=.4, accepted=accepted)


class AnimaWD14Tests(TestCase):
    def setUp(self):
        self.model_resolver = self.enterContext(patch('backend.services.anima_models.resolve',
            return_value=dict(id='approved-fixture', label='Approved fixture')))

    def test_tags_only_keeps_selected_categories_without_bonsai(self):
        rows = [score('cirno', 'character'), score('touhou', 'series', False),
                score('blue_hair', 'general')]
        with patch.object(backend, 'complete_image') as vision, patch.object(backend, 'complete_text') as text:
            result = backend.generate(dict(mode='image', engine='wd14', wd14_tags=rows), Mock(spec=[]))
        vision.assert_not_called()
        text.assert_not_called()
        self.model_resolver.assert_not_called()
        self.assertEqual(set(result['variants']['base']), {'tags'})
        self.assertEqual('masterpiece,\nbest quality,\nscore_7,\n\ncirno,\n\nblue hair',
                         result['variants']['base']['tags']['positive'])
        self.assertNotIn('touhou', result['variants']['base']['tags']['positive'])

    def test_ratings_follow_structured_tags_in_each_bonsai_mode(self):
        cases = [
            ('text', 'bonsai', 'Draw a castle.', None),
            ('text', 'bonsai', 'Draw a castle. Include the safe rating tag.', 'safe'),
            ('image', 'bonsai', '', None),
            ('image', 'bonsai', '', 'sensitive'),
            ('image', 'hybrid', '', None),
            ('image', 'hybrid', 'Use the safe rating tag.', 'safe'),
        ]
        ratings = {'safe', 'sensitive', 'nsfw', 'explicit'}
        for mode, engine, instruction, rating in cases:
            with self.subTest(mode=mode, engine=engine, rating=rating):
                natural = 'A castle stands on a hill. Stone walls surround it.'
                tags = [dict(text='castle', kind='general')]
                if rating:
                    tags.append(dict(text=rating, kind='meta'))
                response = dict(tags=tags, natural_language=natural, negative_candidates=[], uncertainties=[])
                if engine == 'hybrid':
                    response['identity_removals'] = []
                completion = dict(output=json.dumps(response), inference_seconds=1, total_seconds=1)
                with patch.object(backend, 'complete_text', return_value=completion) as text, \
                        patch.object(backend, 'complete_image', return_value=completion) as vision, \
                        patch.object(backend.uploads, 'preview', return_value='preview'):
                    output = backend.generate(dict(mode=mode, engine=engine, instruction=instruction,
                                                   image='YQ==', wd14_tags=[]), Mock(spec=[]))
                (text if mode == 'text' else vision).assert_called_once()
                self.assertEqual((text if mode == 'text' else vision).call_args.kwargs['max_tokens'], 1700)
                for checkpoint, formats in output['variants'].items():
                    prefix = ['masterpiece', 'best quality', 'score_7'] if checkpoint == 'base' else []
                    front = prefix + ([rating] if rating else [])
                    tag_line = ',\n'.join(front) + ',\n\ncastle' if front else 'castle'
                    self.assertEqual(formats['tags']['positive'], tag_line)
                    self.assertEqual(formats['hybrid']['positive'], tag_line + '\n\n' + natural)
                    natural_prefix = prefix + ([rating] if rating else [])
                    self.assertEqual(formats['natural']['positive'],
                                     ', '.join(natural_prefix) + '. ' + natural if natural_prefix else natural)
                    self.assertFalse(ratings.intersection(tag.rstrip(',') for tag in formats['tags']['negative'].splitlines()))

    def test_hybrid_protects_adopted_tags_and_does_not_append_source_background(self):
        result = dict(tags=[dict(text='castle', kind='general'), dict(text='renamed', kind='character'),
                            dict(text='false_candidate', kind='general')],
                      natural_language='A castle stands under the sky.',
                      negative_candidates=[], uncertainties=[])
        evidence = [score('cirno', 'character'), score('touhou', 'series'),
                    score('false_candidate', 'character', False), score('white_background', 'general')]
        adopted = backend.identity_tags(result, evidence, [dict(tag='cirno', instruction_quote='invented')],
                                        'Change the background to a castle.')
        self.assertEqual([t['text'] for t in adopted], ['cirno', 'touhou'])
        self.assertEqual([t['text'] for t in result['tags']], ['cirno', 'touhou', 'castle'])
        backend.identity_tags(result, evidence, [dict(tag='cirno', instruction_quote='Remove Cirno')],
                              'Remove Cirno from the scene.')
        self.assertEqual([t['text'] for t in result['tags']], ['touhou', 'castle'])

    def test_invalid_wd14_evidence_fails_before_inference(self):
        rows = [dict(score('cirno', 'character'), confidence=float('nan'))]
        with patch.object(backend, 'complete_image') as vision:
            with self.assertRaises(ValueError):
                backend.generate(dict(mode='image', engine='hybrid', wd14_tags=rows), Mock(spec=[]))
        vision.assert_not_called()
