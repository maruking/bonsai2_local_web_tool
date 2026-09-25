"""B-4 rules and persistence tests; synthetic QA only, no GPU/filesystem scanning."""
import copy
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from data_fixture import migrate, PROJECT
import sys
sys.path.insert(0, str(PROJECT))
from backend.services.database import DatabaseFactory
from backend.services.search import Query
from features.quality_gate.service import Service
from features.quality_gate.rules import load
from features.multi_caption import dialect_public


def issue(ident='i', source='DETERMINISTIC', severity='HIGH', category='ALPHA', **values):
    return dict(id=ident, source=source, severity=severity, category=category,
                observation='fixture observation', confidence=1, status='Accepted', **values)


class QualityGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = DatabaseFactory(Path(self.tmp.name)/'test.db')
        migrate(self.db.path)
        self.qa = dict(id='qa-fixture', version=1, filename='fixture.png', source_asset_id='asset', preview_asset_id='preview',
                       decision='RETRY', decision_manual=False, mode='GENERAL', ai_status='SUCCEEDED',
                       metrics=dict(width=80, height=60, transparent_fraction=1), issues=[issue()], context={})
        self.rules = load()
        self.source = SimpleNamespace(snapshot=lambda ident: copy.deepcopy(self.qa))
        self.service = Service(self.db, self.source, dialect_public, lambda: copy.deepcopy(self.rules))

    def draft(self, preset='general', dialect='sdxl'):
        return self.service.draft(dict(source_qa_id=self.qa['id'], preset=preset, dialect=dialect))

    def create(self, draft=None, **edits):
        d = draft or self.draft()
        return self.service.create(dict(source_qa_id=self.qa['id'], preset=d['package']['preset'], dialect=d['package']['dialect'],
                                        source_hash=d['source_hash'], rule_hash=d['rule_hash'], **edits))

    def test_deterministic_high_retry_with_clear_condition(self):
        before = copy.deepcopy(self.qa)
        p = self.draft()['package']
        self.assertEqual(p['decision'], 'RETRY')
        self.assertEqual(p['evaluated_issues'][0]['trust'], 'HIGH')
        self.assertTrue(p['retry_eligible'])
        self.assertEqual(p['retry_conditions'][0]['metric'], 'transparent_fraction')
        self.assertFalse(p['auto_execute'])
        self.assertEqual(self.qa, before)

    def test_vision_high_is_advisory_even_with_unsafe_config(self):
        self.qa['issues'] = [issue(source='BONSAI_VISION', category='HANDS')]
        self.rules['sources']['BONSAI_VISION']['actions']['HIGH'] = 'BLOCK'
        p = self.draft()['package']
        self.assertEqual(p['decision'], 'REVIEW')
        self.assertFalse(p['retry_eligible'])
        self.assertTrue(p['manual_review_required'])
        self.assertEqual(p['blocking_issues'], [])

    def test_dismissed_never_contributes_to_outputs(self):
        self.qa['issues'][0]['status'] = 'Dismissed'
        p = self.draft()['package']
        self.assertEqual(p['decision'], 'PASS')
        self.assertEqual(len(p['dismissed_issues']), 1)
        for key in ('blocking_issues','review_issues','retry_issues','negative_candidates','avoid_candidates','retry_conditions','regeneration_guidance'):
            self.assertEqual(p[key], [])

    def test_severity_and_qa_and_gate_decision_precedence(self):
        self.qa['issues'][0]['override_severity'] = 'LOW'
        self.qa.update(decision_manual=True, decision='REVIEW')
        p = self.draft()['package']
        self.assertEqual(p['rule_candidate'], 'PASS')
        self.assertEqual(p['decision'], 'REVIEW')
        self.assertEqual(p['evaluated_issues'][0]['severity'], 'HIGH')
        saved = self.create(user_decision='BLOCK', notes='manual block')
        self.assertEqual(saved['package']['decision'], 'BLOCK')
        self.assertFalse(saved['package']['downstream_allowed'])
        saved = self.service.save(dict(id=saved['id'], version=saved['version'], user_decision='AUTO', notes='clear Gate override'))
        self.assertEqual(saved['package']['decision'], 'REVIEW')
        with self.assertRaises(ValueError):
            self.service.save(dict(id=saved['id'], version=1, user_decision='PASS'))

    def character(self):
        self.qa['context'] = dict(character=dict(id='c', name='Character fixture', locks=[dict(id='hair', name='Hair color', value='blonde')], variables=[dict(id='dress', value='blue')]))
        self.qa['issues'] = [issue(source='BONSAI_VISION', category='HAIR', kind='character_differences', attribute_id='hair'),
                             issue(ident='variable', source='BONSAI_VISION', category='CLOTHING', kind='character_differences', attribute_id='dress')]

    def test_lock_condition_variable_exclusion_strict_priority(self):
        self.character()
        p = self.draft('character_strict', 'flux')['package']
        self.assertEqual(p['decision'], 'REVIEW')
        self.assertEqual(len(p['retry_conditions']), 1)
        self.assertEqual(p['retry_conditions'][0]['expected'], 'blonde')
        self.assertEqual(p['excluded_issues'][0]['id'], 'variable')
        self.assertIn('blonde', p['avoid_instructions'][0])
        self.assertEqual(p['regeneration_guidance'][0]['priority'], 'HIGH')
        self.assertFalse(p['retry_eligible'])

    def test_general_excludes_identity_strict_requires_character(self):
        self.qa['issues'] = [issue(source='BONSAI_VISION', category='IDENTITY')]
        self.assertEqual(self.draft()['package']['decision'], 'PASS')
        with self.assertRaises(ValueError): self.draft('character_strict')
        self.character()
        self.qa['issues'] = [issue(source='BONSAI_VISION', category='IDENTITY')]
        self.assertEqual(self.draft('character_strict')['package']['decision'], 'REVIEW')

    def test_prompt_constraint_is_exact_and_manual(self):
        self.qa['context'] = dict(prompt=dict(id='p', version=4, prompt='red dress; lettering is intentional'))
        self.qa['issues'] = [issue(source='BONSAI_VISION', category='PROMPT_MISMATCH')]
        p = self.draft(dialect='krea2')['package']
        self.assertEqual(p['retry_conditions'][0]['expected'], self.qa['context']['prompt']['prompt'])
        self.assertEqual(p['retry_conditions'][0]['prompt_version'], 4)
        self.assertEqual(p['decision'], 'REVIEW')
        self.assertFalse(p['retry_conditions'][0]['retry_eligible'])
        self.qa['context'] = {}
        self.assertEqual(self.draft()['package']['retry_conditions'], [])

    def test_dialects_and_no_unobserved_negative_list(self):
        self.qa['issues'] = [issue(source='BONSAI_VISION', category='HANDS')]
        for dialect in ('sdxl', 'pony'):
            p = self.draft(dialect=dialect)['package']
            self.assertEqual(p['negative_prompt'], 'malformed hands')
            self.assertEqual(p['negative_candidates'][0]['source_issue_id'], 'i')
            self.assertEqual(p['avoid_instructions'], [])
        for dialect in ('flux', 'krea2', 'generic'):
            p = self.draft(dialect=dialect)['package']
            self.assertEqual(p['negative_prompt'], '')
            self.assertTrue(p['avoid_instructions'])
        with self.assertRaises(ValueError): self.draft(dialect='unknown')

    def test_persistence_hash_stale_missing_source_rules_and_recreate(self):
        saved = self.create(notes='B4 saved fixture')
        before = copy.deepcopy(saved['qa'])
        self.assertEqual(self.service.get(saved['id'])['source_state'], 'CURRENT')
        self.qa['version'] += 1
        self.qa['issues'][0]['status'] = 'Dismissed'
        stale = self.service.get(saved['id'])
        self.assertEqual(stale['source_state'], 'STALE')
        self.assertEqual(stale['qa'], before)
        self.assertFalse(stale['package']['retry_eligible'])
        self.assertFalse(stale['package']['downstream_allowed'])
        new = self.create()
        self.assertNotEqual(new['id'], saved['id'])
        self.assertEqual(new['source_state'], 'CURRENT')
        self.rules['version'] = 'changed'
        self.assertEqual(self.service.get(new['id'])['rule_state'], 'STALE')
        def missing(ident): raise ValueError('QA not found')
        self.source.snapshot = missing
        self.assertEqual(self.service.get(saved['id'])['source_state'], 'SOURCE_UNAVAILABLE')

    def test_preview_conflict_and_running_source(self):
        preview = self.draft()
        self.qa['version'] += 1
        with self.assertRaises(ValueError): self.create(preview)
        preview = self.draft()
        self.rules['version'] = 'changed'
        with self.assertRaises(ValueError): self.create(preview)
        self.qa['ai_status'] = 'RUNNING'
        with self.assertRaises(ValueError): self.draft()

    def test_conflicting_evidence_and_hash_without_version_change(self):
        self.qa['issues'][0]['conflicts_with'] = ['another-observation']
        p = self.draft()['package']
        self.assertTrue(p['manual_review_required'])
        self.assertFalse(p['retry_eligible'])
        saved = self.create()
        self.qa['issues'][0]['observation'] = 'updated without version bump'
        self.assertEqual(self.service.get(saved['id'])['source_state'], 'STALE')

    def test_search_history_and_cpu_off_incomplete_review(self):
        self.qa.update(ai_status='NOT_RUN', issues=[])
        self.assertEqual(self.draft()['package']['decision'], 'REVIEW')
        self.character()
        self.qa['context'].update(workflow=dict(id='w', name='Workflow fixture'), model=dict(id='m', filename='Model fixture'))
        saved = self.create(notes='Searchable fixture')
        for word in ('Searchable', 'Character', 'Workflow', 'Model', 'HAIR', 'REVIEW'):
            rows = self.service.repository.search(Query(word, {}, 5, 0))['items']
            self.assertEqual(rows[0]['record_id'], saved['id'])
        self.assertEqual(self.db.inspect()['integrity'], ['ok'])
        self.assertEqual(self.db.inspect()['foreign_keys'], [])


if __name__=='__main__': unittest.main()
