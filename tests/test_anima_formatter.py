from collections import Counter
from unittest import TestCase
from unittest.mock import patch

from data_fixture import PROJECT
from backend.services.prompt_tags import scan_prompt_tags
from features.anima_prompt.formatter import Formatter


SAMPLE = ('blue eyes, sitting, masterpiece, watercolor (medium),\n'
          'white dress, mountain, 1girl, long hair, score_7,\n'
          'soft lighting, smile, river, looking at viewer,\n'
          'best quality, black hair, wide angle, handbag,\n'
          'soft shadows, paper texture, outdoors, adult woman')


class FormatterTests(TestCase):
    def setUp(self):
        self.formatter = Formatter()

    def test_sample_groups_and_idempotence(self):
        result = self.formatter.format(SAMPLE)
        self.assertEqual(result, '\n\n'.join([
            'masterpiece,\nscore_7,\nbest quality,', '1girl,',
            'blue eyes,\nlong hair,\nblack hair,\nadult woman,', 'white dress,',
            'smile,\nlooking at viewer,', 'sitting,', 'handbag,', 'wide angle,',
            'mountain,\nriver,\noutdoors,', 'soft lighting,\nsoft shadows,',
            'watercolor (medium),\npaper texture',
        ]))
        self.assertEqual(self.formatter.format(result), result)
        self.assertEqual(Counter(scan_prompt_tags(SAMPLE)[0]), Counter(scan_prompt_tags(result)[0]))

    def test_verbatim_tags_and_caption(self):
        roles = {'cirno': 'character', 'touhou': 'copyright'}
        def lookup(key, **kwargs):
            category = roles.get(key)
            return [{'name': key, 'source': 'danbooru', 'category': category}] if category else []
        caption = 'A woman sits, holding her hat.\r\nA river flows nearby.  '
        text = (r'''unknown_tag, "a,b", (anime coloring:1.5), (soft lighting:1.5), score_7, @artist name, cirno (touhou), touhou, <lora:Example:0.8>, embedding:Example, unknown_tag, tag (with, commas), tag \(escaped\)'''
                + '\n\n' + caption)
        with patch.object(self.formatter.dictionary, 'lookup', side_effect=lookup):
            result = self.formatter.format(text)
            self.assertTrue(result.startswith('score_7,\n\ncirno (touhou),\n\ntouhou,\n\n@artist name,'))
            self.assertEqual(self.formatter.format(result), result)
        before, after = scan_prompt_tags(text), scan_prompt_tags(result)
        self.assertEqual(Counter(before[0]), Counter(after[0]))
        self.assertEqual(after[1], caption)
        self.assertIn('TriggerName,\n\nblue eyes', self.formatter.layout(
            ['blue eyes', 'TriggerName'], kinds={'TriggerName': 'literal'}))

    def test_preserves_context_sensitive_inputs(self):
        for text in (
            'blue eyes, BREAK, red hair', 'red hair, [one:two:0.5], 1girl',
            'ye-pop\nTitle\nBright artwork, deep blue.', 'deviantart\nFlame\nFull caption',
            'red hair, regional prompt: blue eyes', 'Trigger: MyToken, red hair, 1girl',
            'A woman stands, holding a hat. A river flows nearby.',
            'masterpiece, @artist. A woman sits, holding a hat.',
            'blue eyes, (missing parenthesis, 1girl',
        ):
            with self.subTest(text=text):
                self.assertEqual(self.formatter.format(text), text)

    def test_multiple_people_get_line_breaks_without_reordering(self):
        for tags in (
            ['2girls', 'sitting side by side', 'blue eyes', 'red hair', 'masterpiece'],
            ['1girl', 'red hair', '1boy', 'blue hair', 'masterpiece'],
        ):
            with self.subTest(tags=tags):
                text = ', '.join(tags)
                formatted = self.formatter.format(text)
                self.assertEqual(formatted, ',\n'.join(tags))
                self.assertEqual(self.formatter.format(text + '\r\n'), formatted)
                self.assertEqual(self.formatter.format(formatted), formatted)

    def test_existing_general_kind_wins_over_same_named_character(self):
        with patch.object(self.formatter.dictionary, 'lookup', return_value=[
            {'name': 'quiet', 'source': 'danbooru', 'category': 'character'},
        ]):
            self.assertEqual(self.formatter.category('quiet'), 3)
            self.assertEqual(self.formatter.category('quiet', 'general'), 16)
        self.assertEqual(self.formatter.category('watercolor', 'general'), 15)
