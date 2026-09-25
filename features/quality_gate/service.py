"""Small synchronous CPU orchestration using read-only owner contracts."""
from copy import deepcopy
from .repository import Repository
from .rules import DECISIONS, digest, load
from .engine import evaluate


class Service:
    def __init__(self, database, source, dialects, rules=load):
        self.repository = Repository(database)
        self.source, self.dialects, self.rules = source, dialects, rules

    def settings(self):
        rules = self.rules()
        return dict(presets=rules['presets'], dialects=self.dialects.dialects(), rule_version=rules['version'], sources=rules['sources'])

    def source_snapshot(self, ident):
        qa = self.source.snapshot(ident)
        if qa.get('ai_status') == 'RUNNING':
            raise ValueError('QA analysis is running; wait for a saved result')
        return qa

    def draft(self, body):
        qa, rules = self.source_snapshot(body['source_qa_id']), self.rules()
        preset, dialect = body.get('preset', 'general'), body.get('dialect', 'generic')
        if preset not in rules['presets']:
            raise ValueError('Unknown Gate preset')
        output_kind = self.dialects.output_kind(dialect)
        package = evaluate(qa, rules, preset, dialect, output_kind)
        return dict(qa=qa, rule=rules, source_hash=digest(qa), rule_hash=digest(rules), package=package,
                    source_qa_id=qa['id'], source_version=qa['version'], source_state='CURRENT', rule_state='CURRENT',
                    user_decision=None, notes='', version=0)

    @staticmethod
    def edits(body):
        decision = body.get('user_decision', 'AUTO')
        notes = body.get('notes', '')
        if decision not in (*DECISIONS, 'AUTO') or not isinstance(notes, str) or len(notes)>8000:
            raise ValueError('Invalid Gate decision/notes')
        return None if decision=='AUTO' else decision, notes

    def create(self, body):
        draft = self.draft(body)
        # A reviewed preview may not be silently replaced by newly edited QA/config.
        if body.get('source_hash') != draft['source_hash'] or body.get('rule_hash') != draft['rule_hash']:
            raise ValueError('QA or rules changed; generate and review a new Gate preview')
        decision, notes = self.edits(body)
        item = self.repository.create(draft['qa'], draft['rule'], draft['source_hash'], draft['rule_hash'], draft['package'], decision, notes)
        return self.decorate(item)

    def get(self, ident):
        return self.decorate(self.repository.get(ident))

    def save(self, body):
        decision, notes = self.edits(body)
        return self.decorate(self.repository.save(body['id'], body['version'], decision, notes))

    def decorate(self, item):
        try:
            qa = self.source.snapshot(item['source_qa_id'])
            state = 'CURRENT' if qa['version']==item['source_version'] and digest(qa)==item['source_hash'] else 'STALE'
        except ValueError as error:
            if str(error) != 'QA not found':
                raise
            state = 'SOURCE_UNAVAILABLE'
        item['source_state'] = state
        item['rule_state'] = 'CURRENT' if digest(self.rules())==item['rule_hash'] else 'STALE'
        package = deepcopy(item['package'])
        package.update(gate_id=item['id'], source_hash=item['source_hash'], source_state=state,
                       rule_hash=item['rule_hash'], rule_state=item['rule_state'],
                       notes=item['notes'], gate_version=item['version'], user_decision=item['user_decision'])
        if item['user_decision']:
            package['decision'] = item['user_decision']
            package['decision_source'] = 'GATE_USER'
            package['reasons'].append('Gate user decision takes precedence: '+item['user_decision'])
        package['retry_eligible'] = bool(package['retry_eligible'] and package['decision']=='RETRY' and state=='CURRENT' and item['rule_state']=='CURRENT')
        package['downstream_allowed'] = package['decision']!='BLOCK' and state=='CURRENT' and item['rule_state']=='CURRENT'
        if state!='CURRENT' or item['rule_state']!='CURRENT':
            package['manual_review_required'] = True
            package['manual_review_notes'].append('Source or rule is stale/unavailable; create a new Gate before downstream use.')
        item['package'] = package
        return item
