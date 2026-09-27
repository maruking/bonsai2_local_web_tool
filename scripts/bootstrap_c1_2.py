"""Record C-1-2 verification against a real local implementation commit."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'webui'))
from backend.services.database import DatabaseFactory
from backend.services.storage import storage
from features.step_tracker.service import Service

PROJECT_ID = 'maru-local-ai-workbench'
START = '1a5eacc0eb791705318e540e1d513493426871d7'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--verify', metavar='RESULT_COMMIT', required=True)
    args = parser.parse_args()
    actual = subprocess.check_output(['git', 'rev-parse', '--verify', args.verify + '^{commit}'],
                                     cwd=ROOT, text=True).strip()
    if actual != args.verify:
        raise ValueError('result_commit must be a full local commit ID')
    service = Service(DatabaseFactory(storage.root('shared_data') / 'maru_workbench.db'), ROOT)
    repo = service.repository
    previous = repo.step(PROJECT_ID, 'C-1')
    row = repo.step(PROJECT_ID, 'C-1-2')
    if not previous or previous['status'] != 'VERIFY':
        raise ValueError('C-1 must remain VERIFY pending MARU acceptance')
    if not row or row['status'] != 'DOING' or row['start_commit'] != START:
        raise ValueError('C-1-2 must be DOING with the recorded start commit')
    result = dict(step=dict(id='C-1-2', title=row['title'], status='VERIFY'),
                  objective=row['objective'], inputs=row['definition'].get('inputs', []),
                  test_plan=['Project bootstrap/template/remote tests', 'C-1 and architecture regressions',
                             'Workbench API and UI inspection', 'SQLite integrity and FK checks'],
                  execution_summary='Root AGENTS and project context, versioned template updates, project bootstrap, and local Git remote preview/apply are implemented.',
                  result='VERIFY; awaiting MARU acceptance. C-1 remains VERIFY.',
                  metrics=dict(project_count=len(repo.projects()), step_count=len(repo.steps(PROJECT_ID)),
                               canonical_template_version=service.bootstrap.version,
                               installed_template_version=service.bootstrap.agents_status(PROJECT_ID)['installed_version'],
                               regression_tests_passed=31),
                  limitations=['Workbench Git remote URL not specified; no hosted remote configured.',
                               'No fetch, push or hosted repository creation was performed.'],
                  decisions=['AGENTS.md is a real file at each project root; no symlink or ai_doc runtime source.',
                             'Project specifics live in PROJECT_CONTEXT.md.',
                             'Template updates require preview and explicit owner apply.'],
                  knowledge_candidates=[], outputs=row['definition'].get('outputs', []), next_step='C-2')
    verified = repo.status(PROJECT_ID, 'C-1-2', 'VERIFY', result=result, result_commit=actual)
    snapshot = service.snapshot(PROJECT_ID, 'C-1-2')
    print(json.dumps({'step': verified['step_id'], 'status': verified['status'],
                      'start_commit': verified['start_commit'], 'result_commit': verified['result_commit'],
                      'snapshot': snapshot['path']}, indent=2))


if __name__ == '__main__':
    main()
