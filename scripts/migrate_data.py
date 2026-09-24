"""Explicit migration procedure; --plan is read-only, --apply backs up and logs first."""
import argparse, sys, datetime, json
from pathlib import Path
PROJECT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(PROJECT/'webui'))
from backend.services.migrations import MigrationRunner,discover
from backend.services.database import DatabaseFactory
from backend.services.storage import storage

def runners(shared=None,chat=None):
    return [MigrationRunner(DatabaseFactory(shared or storage.root('shared_data')/'maru_workbench.db'),discover(PROJECT,shared=True,database='shared')),
            MigrationRunner(DatabaseFactory(chat or storage.root('project_data')/'chats.sqlite3'),discover(PROJECT,database='chat'))]
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');parser.add_argument('--plan',action='store_true');args=parser.parse_args()
    stamp=datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    selected=runners()
    print(json.dumps([{'database':str(r.database.path),'plan':r.plan()} for r in selected],indent=2))
    for index,runner in enumerate(selected):
        if args.apply:runner.apply(PROJECT/f'results/stage4-migration-{stamp}-{index}.json',storage.root('backup')/f'migration-{stamp}-{index}.db')
