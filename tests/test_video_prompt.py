"""Isolated completion cases A–G; inference is mocked, offline paths must not call it."""
from data_fixture import migrate
import base64
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

P = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(P / 'webui'))
import workbench as wb
import prompt_library as lib
import character_manager as cm
import video_prompt as vp


class VideoPromptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='maru-video-')
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.patchers = [patch.object(lib, 'DATA', root), patch.object(lib, 'DB', root / 'test.db'),
            patch.object(lib, 'ASSETS', root / 'assets'), patch.object(cm, 'ASSETS', root / 'characters'), patch.object(cm, 'DB',root/'test.db'),
            patch.object(wb, 'JOBS', root / 'jobs'),patch.object(wb,'ASSET_DB',root/'test.db')]
        for p in self.patchers:
            p.start(); self.addCleanup(p.stop)
        migrate(lib.DB)
        lib.init(); cm.init()
        self.raw = (P / 'tests/vision-fixture.png').read_bytes()
        self.job = wb.upload(dict(name='scene.png', data=base64.b64encode(self.raw).decode()))
        self.analysis = dict(subject='An adult princess', pose='standing', face_gaze='looking forward',
            clothing='a long skirt and ribbon', hair='long blonde hair', environment='castle corridor with visible fire',
            lighting='warm torchlight', composition='Full body, eye level')
        self.plan = vp.propose(self.analysis, 5)
        self.body = dict(job_id=self.job['id'], target='seedance', analysis=self.analysis, plan=self.plan)

    def test_analysis_and_conservative_motion(self):
        with patch.object(wb, 'completion', return_value={'output':json.dumps(self.analysis)}) as call:
            result = vp.analyze(self.body, object())
            self.assertEqual(result['analysis'], self.analysis)
            self.assertTrue(str(call.call_args.args[3]).endswith('image.png'))
        self.assertEqual(wb.read_job(self.job['id'])['video_analysis'], self.analysis)
        self.assertIn('skirt sways', self.plan['motion']['clothing'])
        self.assertIn('long hair', self.plan['motion']['hair'])
        self.assertIn('flames', self.plan['motion']['environment'])
        absent = vp.propose(dict(clothing='no skirt. no ribbon', hair='short hair', environment='no fire; no rain'))
        self.assertEqual(absent['motion']['clothing'], '')
        self.assertEqual(absent['motion']['environment'], '')
        self.assertIn('minimal', absent['motion']['hair'])
        self.assertEqual(self.plan['lighting_mode'], 'No Change')

    def test_manual_dialects_preservation_and_suggestions(self):
        self.plan['camera'] = 'Slow Dolly In'
        self.plan['suggested'] = [{'text':'New rain falls.', 'enabled':False}]
        with patch.object(wb, 'completion', side_effect=AssertionError('Offline action loaded model')):
            result = vp.build(self.body)
            self.assertIn('5 seconds', result['prompt'])
            self.assertIn('camera slowly moves toward', result['prompt'])
            self.assertNotIn('New rain', result['prompt'])
            self.assertEqual(result['negative_prompt'], '')
            outputs = vp.action(dict(self.body, action='compare'), None)
            self.assertEqual(len(outputs), 5)
            self.assertIn('integrated_multimodal_description:', outputs['minimax_h3']['prompt'])
            self.assertIn('identity drift', outputs['wan']['negative_prompt'])
            self.plan['suggested'][0]['enabled'] = True
            self.plan['preserve']['face'] = False
            self.assertIn('New rain', vp.build(self.body)['prompt'])
            self.assertNotIn('Preserve face from', vp.build(self.body)['prompt'])

    def test_character_relation_edit_save_reopen(self):
        c = cm.save_character(dict(name='Princess A', tags=[]))
        c = cm.add_reference(dict(character_id=c['id'], filename='princess.png',
            data=base64.b64encode(self.raw).decode(), type='ORIGINAL', main=True))
        cid, rid = c['id'], c['main_reference_id']
        cm.attribute(dict(character_id=cid, category='HAIR', name='Hair Color', value='blonde', lock_state='LOCK'))
        cm.attribute(dict(character_id=cid, category='EYES', name='Eye Color', value='blue', lock_state='LOCK'))
        with patch.object(wb, 'completion', side_effect=AssertionError('Offline model load')):
            job = cm.reference_job(None, rid)
            body = dict(self.body, job_id=job['id'], reference_id=rid, character_id=cid)
            built = vp.build(body)
            self.assertIn('Hair Color: blonde', built['prompt'])
            self.assertIn('Eye Color: blue', built['prompt'])
            record = vp.save(dict(body, prompt='USER EDITED latest prompt', tags=['qa']))
            self.assertEqual(record['type'], 'Video')
            self.assertEqual(record['prompt'], 'USER EDITED latest prompt')
            self.assertEqual(record['metadata']['character_id'], cid)
            self.assertEqual(record['metadata']['reference_id'], rid)
            self.assertEqual(record['metadata']['duration'], 5)
            self.assertEqual(record['metadata']['reference_image'], record['reference'])
            source = next(a for a in record['assets'] if a['role'] == 'source_image')
            self.assertEqual((lib.ASSETS / source['path']).read_bytes(), self.raw)
            lib.init()
            reopened = lib.get(record['id'])
            reopened['prompt'] = 'Edited while OFF'
            updated = lib.save(reopened)
            self.assertEqual(updated['version'], 2)
            self.assertEqual(updated['metadata']['video_plan'], record['metadata']['video_plan'])
            # A Library record is portable even after its upload job is unavailable.
            restored = vp.save(dict(body, job_id=None, source_record_id=record['id'], prompt='Reused saved source'))
            self.assertEqual(restored['reference'], record['reference'])
            self.assertEqual(restored['assets'], record['assets'])
            # Conflicting Vision identity does not override Character LOCK attributes.
            body['analysis'] = dict(self.analysis, subject='A woman with purple eyes', hair='red hair')
            locked = vp.build(body)['prompt']
            self.assertNotIn('purple eyes', locked)
            self.assertNotIn('red hair', locked)

    def test_preset_extension_without_planner_changes(self):
        directory = Path(self.tmp.name) / 'presets'
        directory.mkdir()
        (directory / 'future.json').write_text(json.dumps(dict(schema_version=1, label='Future',
            template='{action} {camera} {timeline} {identity}', negative_supported=False)), encoding='utf-8')
        with patch.object(vp, 'PRESETS', directory):
            self.assertIn('source pose', vp.build(dict(self.body, target='future'))['prompt'])

    def test_timeline_validation_and_vision_failure(self):
        for start, end in [(2, 3.5), (float('nan'), 3.5), (1.5, 9)]:
            body = copy.deepcopy(self.body)
            body['plan']['timeline'][1].update(start=start, end=end)
            with self.assertRaises(ValueError): vp.build(body)
        with patch.object(wb, 'completion', return_value={'output':'not JSON'}):
            self.assertIn('Manual Mode', vp.analyze(self.body, None)['error'])
        with patch.object(wb, 'completion', side_effect=RuntimeError('Vision unavailable')):
            with self.assertRaises(RuntimeError): vp.analyze(self.body, None)
            self.assertTrue(vp.build(self.body)['prompt'])
        self.assertEqual(self.plan['timeline'][-1]['end'], 5)

    def test_image_studio_shared_asset_regression(self):
        body = dict(job_id=self.job['id'], target='generic', prompt='Image studio latest edit', selected_tags=['test'],
            record={'title':'Image regression', 'prompt':'Image studio latest edit'})
        record = lib.studio(body, True)['record']
        self.assertEqual(record['type'], 'Image')
        self.assertEqual(record['prompt'], body['prompt'])
        self.assertEqual(next(a['path'] for a in record['assets'] if a['role']=='reference_image'), record['reference'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
