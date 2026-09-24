"""Explicit temporary database setup; production init only diagnoses."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"webui"))
from backend.services.database import DatabaseFactory
from backend.services.migrations import MigrationRunner,discover
PROJECT=Path(__file__).resolve().parents[1]
def migrate(path, chat=False):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    runner=MigrationRunner(DatabaseFactory(path),discover(PROJECT,shared=not chat,database='chat' if chat else 'shared'))
    return runner.apply(path.with_suffix('.plan.json'),path.with_suffix('.before.db'))
