"""Compare original tables and every backed-up data file without modifying either."""
from pathlib import Path
from contextlib import closing
import argparse,sqlite3,json,hashlib
from collections import Counter
PROJECT=Path(__file__).resolve().parents[1];ROOT=PROJECT.parents[1]
def verify(backup):
    tables={};files=0;failures=[]
    for old,current in [(backup/'shared-data/maru_workbench.db',ROOT/'data/maru_workbench.db'),(backup/'project/data/chats.sqlite3',PROJECT/'data/chats.sqlite3')]:
        with closing(sqlite3.connect(old)) as before,closing(sqlite3.connect(current)) as after:
            for (name,) in before.execute("SELECT name FROM sqlite_master WHERE type='table'"):
                if name=='sqlite_sequence':continue # Internal allocation counters change for newly added QA rows.
                query='SELECT * FROM "'+name+'"'
                left=sorted(before.execute(query).fetchall(),key=repr);right=sorted(after.execute(query).fetchall(),key=repr)
                tables[current.name+':'+name]={'before':len(left),'after':len(right),'original_rows_unchanged':not (Counter(left)-Counter(right))}
                if Counter(left)-Counter(right):failures.append('table:'+name)
            if after.execute('PRAGMA foreign_key_check').fetchall():failures.append('FK:'+str(current))
            if after.execute('PRAGMA integrity_check').fetchone()[0]!='ok':failures.append('integrity:'+str(current))
    for folder,destination in [(backup/'shared-data',ROOT/'data'),(backup/'project/data',PROJECT/'data')]:
        for file in folder.rglob('*'):
            if not file.is_file() or file.suffix in ('.db','.sqlite3','.log'):continue
            target=destination/file.relative_to(folder);files+=1
            if not target.is_file() or hashlib.sha256(file.read_bytes()).digest()!=hashlib.sha256(target.read_bytes()).digest():failures.append(str(target))
    result=dict(tables=tables,original_files_verified=files,failures=failures)
    (PROJECT/'results/stage5-original-data-verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2));return not failures
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--backup',type=Path,required=True)
    raise SystemExit(0 if verify(parser.parse_args().backup) else 1)
