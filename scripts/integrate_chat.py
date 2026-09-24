"""Explicit Stage 6 migration. Stop Workbench first. Never writes the old database."""
import json,sqlite3,hashlib,argparse,datetime,sys
from pathlib import Path
from contextlib import closing
P=Path(__file__).resolve().parents[1];sys.path.insert(0,str(P/'webui'))
from backend.services.database import DatabaseFactory
from backend.services.migrations import MigrationRunner,discover
from backend.services.storage import storage

def transfer(old,new,apply=False):
 with closing(sqlite3.connect(Path(old).resolve().as_uri()+'?mode=ro',uri=True)) as source:
  source.row_factory=sqlite3.Row
  assert source.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
  assert not source.execute('PRAGMA foreign_key_check').fetchall()
  rows={t:[dict(r) for r in source.execute('SELECT * FROM '+t+' ORDER BY id')] for t in ('chats','messages')}
 digest=hashlib.sha256(json.dumps(rows,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
 report={'source_hash':digest,'chats':len(rows['chats']),'messages':len(rows['messages']),'apply':apply}
 database=DatabaseFactory(new)
 if not apply:return report
 with database.transaction() as con:
  for table,values in rows.items():
   for row in values:
    previous=con.execute('SELECT * FROM '+table+' WHERE id=?',(row['id'],)).fetchone()
    if previous:
     if dict(previous)!=row:raise ValueError('Chat ID/content collision; stopped without overwrite')
    else:con.execute('INSERT INTO '+table+' ('+','.join(row)+') VALUES ('+','.join('?' for _ in row)+')',tuple(row.values()))
  for table,values in rows.items():
   for row in values:
    assert dict(con.execute('SELECT * FROM '+table+' WHERE id=?',(row['id'],)).fetchone())==row
  assert not con.execute('PRAGMA foreign_key_check').fetchall()
  assert con.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
  report['all_columns_and_message_order_equal']=True
  con.execute('INSERT OR REPLACE INTO chat_import_state VALUES(?,?,?)',('legacy_chat',digest,json.dumps(report)))
 return report
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');args=parser.parse_args()
 old=P/'data/chats.sqlite3';new=storage.root('shared_data')/'maru_workbench.db'
 stamp=datetime.datetime.now().strftime('%Y%m%d-%H%M%S');runner=MigrationRunner(DatabaseFactory(new),discover(P,shared=True,database='shared'))
 plan={'migrations':runner.plan(),'chat_copy':transfer(old,new)}
 (P/'results/stage6-migration-plan.json').write_text(json.dumps(plan,indent=2),encoding='utf-8');print(json.dumps(plan,indent=2))
 if args.apply:
  runner.apply(P/'results/stage6-migration-applied.json',storage.root('backup')/('stage6-pre-migration-'+stamp+'.db'))
  report=transfer(old,new,True);(P/'results/stage6-chat-transfer.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))
