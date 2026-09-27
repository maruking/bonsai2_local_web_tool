import json,time
from backend.services.search import result,page

def dump(value):return json.dumps(value,ensure_ascii=False,allow_nan=False)

class Repository:
    def __init__(self,database):self.database=database
    def create(self,item):
        with self.database.transaction() as con:
            con.execute('''INSERT INTO metadata_exports(id,job_id,created,preset,formats_json,fields_json,selection_json,options_json,output_dir,status,counts_json,warnings_json,notes,search_text)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',(item['id'],item['job_id'],time.time(),item['preset'],dump(item['formats']),dump(item['fields']),dump(item['asset_ids']),dump(item['options']),item['output_dir'],'RUNNING',dump(item['counts']),dump(item['warnings']),item['notes'],item['search_text']))
    def finish(self,ident,status,counts,warnings,manifest_path,duration):
        with self.database.transaction() as con:
            con.execute('UPDATE metadata_exports SET completed=?,status=?,counts_json=?,warnings_json=?,manifest_path=?,duration=? WHERE id=?',(time.time(),status,dump(counts),dump(warnings),manifest_path,duration,ident))
    def get(self,ident):
        with self.database.connect() as con:row=con.execute('SELECT * FROM metadata_exports WHERE id=?',(ident,)).fetchone()
        if not row:raise ValueError('Export not found')
        item=dict(row)
        for key in ('formats','fields','selection','options','counts','warnings'):item[key]=json.loads(item.pop(key+'_json'))
        return item
    def list(self,limit=20,offset=0):
        with self.database.connect() as con:ids=[r[0] for r in con.execute('SELECT id FROM metadata_exports ORDER BY created DESC LIMIT ? OFFSET ?',(min(50,max(1,int(limit))),max(0,int(offset))))]
        return [self.get(ident) for ident in ids]
    def search(self,q):
        sql='';args=[]
        for word in q.text.split():sql+=' AND instr(lower(preset||formats_json||selection_json||notes||output_dir||warnings_json||search_text),lower(?))>0';args.append(word)
        with self.database.connect() as con:rows=con.execute('SELECT id,preset,status,notes,created,output_dir,formats_json,selection_json FROM metadata_exports WHERE 1=1'+sql+' ORDER BY created DESC LIMIT ? OFFSET ?',(*args,q.limit+1,q.offset)).fetchall()
        return page([result('metadata_export','metadata_export',r['id'],r['preset']+' · '+r['status'],r['notes'],'metadata_export',metadata=dict(created=r['created'],formats=json.loads(r['formats_json']),asset_count=len(json.loads(r['selection_json'])),output_dir=r['output_dir'])) for r in rows],q)
