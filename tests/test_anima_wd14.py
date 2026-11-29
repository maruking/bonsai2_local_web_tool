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
    def test_tags_only_keeps_selected_categories_without_bonsai(self):
        rows = [score('cirno', 'character'), score('touhou', 'series', False),
                score('blue_hair', 'general')]
        with patch.object(backend, 'complete_image') as vision, patch.object(backend, 'complete_text') as text:
            result = backend.generate(dict(mode='image', engine='wd14', wd14_tags=rows), Mock(spec=[]))
        vision.assert_not_called()
        text.assert_not_called()
        self.assertEqual(set(result['variants']['base']), {'tags'})
        self.assertIn('cirno, blue hair', result['variants']['base']['tags']['positive'])
        self.assertNotIn('touhou', result['variants']['base']['tags']['positive'])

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
