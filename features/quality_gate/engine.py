"""Pure policy evaluation of saved QA. Suggestions never execute generation."""
from copy import deepcopy
from .rules import DECISIONS


def evaluate(qa, rules, preset, dialect, output_kind):
    policy = rules['presets'][preset]
    context = qa.get('context', {})
    character = context.get('character', {})
    if policy.get('require_character') and not character:
        raise ValueError('Character Strict requires a QA Character snapshot')
    locks = {a['id']: a for a in character.get('locks', [])}
    variables = {a['id'] for a in character.get('variables', [])}
    prompt = context.get('prompt', {})
    package = dict(schema_version=1, source_qa_id=qa['id'], preset=preset, dialect=dialect,
                   source_qa_version=qa['version'], qa_decision=qa['decision'],
                   rule_version=rules['version'], character_id=character.get('id'),
                   prompt_id=prompt.get('id'), workflow_id=context.get('workflow', {}).get('id'),
                   model_id=context.get('model', {}).get('id'),
                   blocking_issues=[], review_issues=[], retry_issues=[], dismissed_issues=[],
                   excluded_issues=[], evaluated_issues=[], negative_candidates=[], avoid_candidates=[],
                   retry_conditions=[], regeneration_guidance=[], manual_review_notes=[], reasons=[],
                   retry_eligible=False, auto_execute=False)
    actions = []
    for raw in qa.get('issues', []):
        issue = deepcopy(raw)
        if issue.get('status') == 'Dismissed':
            package['dismissed_issues'].append(issue)
            continue
        attribute = issue.get('attribute_id')
        comparison = issue.get('kind') == 'character_differences' or bool(attribute)
        if attribute in variables or (comparison and attribute not in locks):
            issue['exclusion_reason'] = 'VARIABLE or missing LOCK; not a gate constraint'
            package['excluded_issues'].append(issue)
            continue
        category = issue.get('category', 'OTHER')
        if policy.get('exclude_identity') and category == 'IDENTITY':
            issue['exclusion_reason'] = 'General preset excludes character identity'
            package['excluded_issues'].append(issue)
            continue
        source = issue.get('source', 'UNKNOWN')
        source_policy = rules['sources'].get(source, rules['sources']['UNKNOWN'])
        severity = issue.get('override_severity') or issue['severity']
        action = source_policy['actions'][severity]
        # Changing trust config cannot turn subjective Vision into autonomous evidence.
        advisory = source not in ('DETERMINISTIC', 'USER_RULE')
        if advisory and action in ('RETRY', 'BLOCK'):
            action = 'REVIEW'
        manual = (advisory and rules['manual_review'].get('advisory', True)) or category in rules['manual_review']['categories']
        if manual and action == 'PASS' and severity in ('MEDIUM', 'HIGH'):
            action = 'REVIEW'
        template = rules['categories'].get(category, rules['categories']['OTHER'])
        priority = 'HIGH' if action in ('BLOCK', 'RETRY') or (severity in ('MEDIUM', 'HIGH') and (comparison or category in policy['priority_categories'])) else template.get('priority', 'MEDIUM')
        if severity in ('INFO', 'LOW') and action == 'PASS':
            priority = 'LOW'
        issue.update(effective_severity=severity, severity_origin='USER_RULE' if issue.get('override_severity') else source,
                     trust=source_policy['trust'], gate_action=action, manual_review_required=manual, priority=priority)
        actions.append(action)
        package['evaluated_issues'].append(issue)
        bucket = {'REVIEW': 'review_issues', 'RETRY': 'retry_issues', 'BLOCK': 'blocking_issues'}.get(action)
        if bucket:
            package[bucket].append(issue['id'])
        reason = f"{issue['id']}: {source} / {source_policy['trust']} / {severity} → {action}"
        package['reasons'].append(reason)
        provenance = dict(source_issue_id=issue['id'], category=category, severity=severity, source=source,
                          trust=source_policy['trust'], confidence=issue.get('confidence'), reason=issue.get('observation', ''),
                          requires_confirmation=manual)
        conditions = []
        avoid = template.get('avoid', '')
        if comparison:
            lock = locks[attribute]
            avoid = f"Keep {lock.get('name', attribute)} unchanged: {lock['value']}."
            conditions.append(dict(type='character_lock', field=attribute, field_name=lock.get('name'), expected=lock['value'], verification='manual'))
        elif category == 'PROMPT_MISMATCH':
            if prompt.get('prompt'):
                avoid = 'Follow these explicit source prompt constraints after manual comparison: ' + prompt['prompt']
                conditions.append(dict(type='prompt_constraint', expected=prompt['prompt'], prompt_id=prompt.get('id'), prompt_version=prompt.get('version'), verification='manual'))
            else:
                avoid = ''
                package['manual_review_notes'].append('Prompt mismatch has no saved explicit Prompt; no constraint invented.')
        metrics = qa.get('metrics', {})
        thresholds = rules['auto_retry']
        if source == 'DETERMINISTIC' and not comparison:
            if category == 'ALPHA' and metrics.get('transparent_fraction', 0) > thresholds['transparent_fraction_max']:
                conditions.append(dict(type='technical', metric='transparent_fraction', condition='max', value=thresholds['transparent_fraction_max'], observed=metrics['transparent_fraction'], verification='deterministic'))
            if category == 'COMPOSITION':
                for metric in ('width', 'height'):
                    if metrics.get(metric, float('inf')) < thresholds['min_'+metric]:
                        conditions.append(dict(type='technical', metric=metric, condition='min', value=thresholds['min_'+metric], observed=metrics[metric], verification='deterministic'))
        confidence = issue.get('confidence')
        for condition in conditions:
            eligible = bool(source == 'DETERMINISTIC' and source_policy.get('auto_retry') and action == 'RETRY'
                            and not manual and condition['verification'] == 'deterministic'
                            and isinstance(confidence, (int, float)) and not isinstance(confidence, bool)
                            and confidence >= thresholds['min_confidence'])
            package['retry_conditions'].append(dict(condition, **provenance, retry_eligible=eligible))
        # INFO describes observations, not defects. Never fill with generic negative lists.
        if severity != 'INFO':
            if output_kind == 'negative' and template.get('negative') and not comparison:
                package['negative_candidates'].append(dict(provenance, text=template['negative']))
            # LOCK/Prompt constraints are retained even for negative-oriented dialects.
            if avoid and (output_kind == 'avoid' or comparison or category == 'PROMPT_MISMATCH'):
                package['avoid_candidates'].append(dict(provenance, text=avoid))
            package['regeneration_guidance'].append(dict(provenance, priority=priority, text=template['strategy'], saved_suggested_fix=issue.get('suggested_fix', '')))
        if manual:
            package['manual_review_notes'].append(f"{issue['id']}: {source} / {category} は目視確認が必要。候補は欠陥確定ではありません。")
    comparisons = [i for i in package['evaluated_issues'] if i.get('attribute_id') or i.get('category')=='PROMPT_MISMATCH']
    conflicts = [i for i in package['evaluated_issues'] if i.get('conflict') or i.get('conflicts_with')]
    if conflicts or len(comparisons)>1:
        package['manual_review_notes'].append('複数の比較条件または明示された競合があります。LOCK・Prompt条件の矛盾を目視確認してください。')
        actions.append('REVIEW')
    candidate = max(actions or ['PASS'], key=DECISIONS.index)
    if qa.get('ai_status') != 'SUCCEEDED' and rules['manual_review'].get('incomplete_qa'):
        if candidate == 'PASS':
            candidate = 'REVIEW'
        package['manual_review_notes'].append('Semantic QA is incomplete; PASS cannot certify overall image quality.')
        package['reasons'].append('Incomplete semantic QA → at least REVIEW')
    qa_override = qa['decision'] if qa.get('decision_manual') else None
    if qa_override and qa_override != candidate:
        package['manual_review_notes'].append(f'QA user decision {qa_override} overrides rule candidate {candidate}; evidence retained.')
    package.update(rule_candidate=candidate, decision=qa_override or candidate, decision_source='QA_USER' if qa_override else 'RULE',
                   qa_user_decision=qa_override, manual_review_required=bool(package['manual_review_notes']))
    package['negative_prompt'] = ', '.join(dict.fromkeys(c['text'] for c in package['negative_candidates']))
    package['avoid_instructions'] = list(dict.fromkeys(c['text'] for c in package['avoid_candidates']))
    package['regeneration_guidance'].sort(key=lambda g: ('HIGH', 'MEDIUM', 'LOW').index(g['priority']))
    if not package['reasons']:
        package['reasons'].append('No active in-scope issue requires retry under this preset.')
    if qa_override:
        package['reasons'].append('Saved QA user decision takes precedence: ' + qa_override)
    package['retry_eligible'] = bool(package['decision'] == 'RETRY' and not package['manual_review_required'] and any(c['retry_eligible'] for c in package['retry_conditions']))
    package['downstream_allowed'] = package['decision'] != 'BLOCK'
    return package
