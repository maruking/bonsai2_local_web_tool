"""Read-only verification against the pre-Stage-6 backup; never repairs data."""
import sqlite3,json,hashlib,collections,argparse
from pathlib import Path
from contextlib import closing
P=Path(__file__).resolve().parents[1];SHARED=P.parents[1]/'data';B=Path('C:/Users/maruk/Models/Bonsai-demo/backups/architecture-stage-6-20260924-171505')
def rows(path,table):
 with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as con:return collections.Counter(con.execute('SELECT * FROM "'+table+'"').fetchall())
def check(old,new):
 with closing(sqlite3.connect(old.resolve().as_uri()+'?mode=ro',uri=True)) as con:tables=[r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
 return {t:{'before':sum(rows(old,t).values()),'after':sum(rows(new,t).values()),'missing_or_changed':sum((rows(old,t)-rows(new,t)).values())} for t in tables}
def main():
 result={'shared_tables':check(B/'shared-data/maru_workbench.db',SHARED/'maru_workbench.db'),'legacy_tables':check(B/'project/data/chats.sqlite3',P/'data/chats.sqlite3')}
 result['integrated_chat']={t:{'before':sum(rows(B/'project/data/chats.sqlite3',t).values()),'after':sum(rows(SHARED/'maru_workbench.db',t).values()),'missing_or_changed':sum((rows(B/'project/data/chats.sqlite3',t)-rows(SHARED/'maru_workbench.db',t)).values())} for t in ('chats','messages')}
 result['old_chat_backup_bytes_equal']=hashlib.sha256((B/'project/data/chats.sqlite3').read_bytes()).hexdigest()==hashlib.sha256((P/'data/chats.sqlite3').read_bytes()).hexdigest()
 old_bytes=(B/'project/data/chats.sqlite3').read_bytes();live_bytes=(P/'data/chats.sqlite3').read_bytes()
 result['old_chat_backup_difference_offsets']=[i for i,(a,b) in enumerate(zip(old_bytes,live_bytes)) if a!=b]
 result['old_chat_payload_equal']=len(old_bytes)==len(live_bytes) and all(i in set(range(24,28))|set(range(40,44))|set(range(92,96)) for i in result['old_chat_backup_difference_offsets'])
 result['old_chat_live_sha256']=hashlib.sha256(live_bytes).hexdigest()
 manifest=json.loads((B/'SHA256.json').read_text(encoding='utf-8'));checked=0;failures=[]
 for name,digest in manifest.items():
  rel=Path(name)
  if not (name.startswith('project\\data\\') or name.startswith('shared-data\\')):continue
  if rel.suffix in ('.db','.sqlite3') or any(str(rel).endswith(s) for s in ('-wal','-shm','.lock')):continue
  live=(P/Path(*rel.parts[1:])) if rel.parts[0]=='project' else SHARED/Path(*rel.parts[1:])
  checked+=1
  if not live.is_file() or hashlib.sha256(live.read_bytes()).hexdigest()!=digest:failures.append(str(live))
 result['files']={'checked':checked,'failures':failures};result['integrity']={}
 for name,path in [('shared',SHARED/'maru_workbench.db'),('legacy',P/'data/chats.sqlite3')]:
  with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as con:result['integrity'][name]={'integrity_check':con.execute('PRAGMA integrity_check').fetchone()[0],'foreign_key_violations':len(con.execute('PRAGMA foreign_key_check').fetchall())}
 result['user_archive_files']=[str(p) for p in Path('C:/Users/maruk/Documents/ai_doc').rglob('*') if p.is_file()]
 (P/'results/stage6-data-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(result,ensure_ascii=False,indent=2))
 assert all(v['missing_or_changed']==0 for k in ('shared_tables','legacy_tables','integrated_chat') for v in result[k].values())
 assert result['old_chat_payload_equal'] and not failures
 assert all(v['integrity_check']=='ok' and v['foreign_key_violations']==0 for v in result['integrity'].values())
if __name__=='__main__':main()
