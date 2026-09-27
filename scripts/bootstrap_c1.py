"""Explicit C-1 backfill: import definitions, then verify against an actual local commit."""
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
START = 'f4408a149e615da064156780a15f93eb1893e9ed'


def commit_exists(value):
    actual = subprocess.check_output(['git', 'rev-parse', '--verify', value + '^{commit}'], cwd=ROOT, text=True).strip()
    if actual != value:
        raise ValueError('result_commit must be a full local commit ID')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--import-definitions', action='store_true')
    parser.add_argument('--verify', metavar='RESULT_COMMIT')
    args = parser.parse_args()
    service = Service(DatabaseFactory(storage.root('shared_data') / 'maru_workbench.db'), ROOT)
    if args.import_definitions:
        previews = service.sync_preview()
        selected = [x for x in previews if x.get('path') in ('project_control/project.yaml', 'project_control/steps/C-1.yaml')]
        if len(selected) != 2 or any(x['action'] == 'CONFLICT' for x in selected):
            raise ValueError('Bootstrap definitions missing or conflicting: ' + str(selected))
        print(json.dumps(service.sync_apply([{'path': x['path'], 'fingerprint': x['fingerprint']} for x in selected]), indent=2))
    if args.verify:
        commit_exists(args.verify)
        repo = service.repository
        row = repo.step(PROJECT_ID, 'C-1')
        if not row or row['status'] != 'DOING' or row['start_commit'] != START:
            raise ValueError('C-1 must be DOING with the baseline start_commit')
        result = dict(step=dict(id='C-1', title='Step Tracker Core', status='VERIFY'),
                      objective=row['objective'], inputs=row['definition'].get('inputs', []),
                      test_plan=['YAML import/sync/status/isolation/migration tests', 'Existing Feature Registry and B-12 regression', 'Workbench UI check'],
                      execution_summary='C-1 Step Tracker Core implemented and verified on the local Workbench.',
                      result='VERIFY; awaiting MARU acceptance before C-2.',
                      metrics=dict(project_count=len(repo.projects()), step_count=len(repo.steps(PROJECT_ID))),
                      limitations=['C-2 Execution Trace, C-3 Compression, C-4 Candidate Review and C-5 Shared Knowledge remain future work.'],
                      decisions=['YAML holds definitions; SQLite holds runtime state.', 'Owner acceptance occurs at next-step start.'],
                      knowledge_candidates=[], outputs=row['definition'].get('outputs', []), next_step='C-2')
        verified = repo.status(PROJECT_ID, 'C-1', 'VERIFY', result=result, result_commit=args.verify)
        snapshot = service.snapshot(PROJECT_ID, 'C-1')
        print(json.dumps({'step': verified['step_id'], 'status': verified['status'],
                          'start_commit': verified['start_commit'], 'result_commit': verified['result_commit'],
                          'snapshot': snapshot['path']}, indent=2))


if __name__ == '__main__':
    main()
