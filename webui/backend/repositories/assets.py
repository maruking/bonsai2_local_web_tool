"""Technical asset ledger only; no Character/Prompt business-table access."""
class AssetRepository:
    def __init__(self, database):self.database=database
    def add(self, value, parent=None):
        with self.database.transaction() as con:
            con.execute('INSERT INTO assets(id,root_id,relative_path,sha256,mime,width,height,created_at,source,role,kind,status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',tuple(value[k] for k in ('id','root_id','relative_path','sha256','mime','width','height','created_at','source','role','kind','status')))
            if parent:con.execute('INSERT INTO asset_relations VALUES(?,?,?)',(parent,value['id'],'derived_from' if value['kind']=='derived' else 'copy_of'))
    def status(self, ident, status, error=''):
        with self.database.transaction() as con:con.execute('UPDATE assets SET status=?,error=? WHERE id=?',(status,error,ident))
    def get(self, ident):
        with self.database.connect() as con:
            row=con.execute('SELECT * FROM assets WHERE id=?',(ident,)).fetchone()
            if not row:raise ValueError('Asset not found')
            return dict(row)
    def find(self, root, relative):
        with self.database.connect() as con:
            row=con.execute('SELECT * FROM assets WHERE root_id=? AND relative_path=?',(root,relative)).fetchone()
            return dict(row) if row else None
    def list(self, limit=100, offset=0, status=None, root_id=None):
        with self.database.connect() as con:
            return [dict(r) for r in con.execute('SELECT * FROM assets WHERE (? IS NULL OR status=?) AND (? IS NULL OR root_id=?) ORDER BY created_at,id LIMIT ? OFFSET ?',(status,status,root_id,root_id,limit,offset))]
    def search(self,query,limit=25,offset=0):
        with self.database.connect() as con:
            return [dict(r) for r in con.execute('''SELECT * FROM assets WHERE status='ready'
                AND (instr(lower(relative_path),lower(?))>0 OR instr(lower(source),lower(?))>0 OR instr(lower(id),lower(?))>0)
                ORDER BY created_at DESC,id DESC LIMIT ? OFFSET ?''',(query,query,query,limit,offset))]

    def classify_legacy(self, ident, role, kind):
        with self.database.transaction() as con:
            con.execute("UPDATE assets SET role=?,kind=? WHERE id=? AND source LIKE 'legacy-%'",(role,kind,ident))

    def roots(self):
        with self.database.connect() as con:
            if not con.execute("SELECT name FROM sqlite_master WHERE name='asset_storage_roots'").fetchone():return {}
            return {r['id']:r['path'] for r in con.execute('SELECT * FROM asset_storage_roots')}
    def register_root(self,ident,path):
        with self.database.transaction() as con:con.execute('INSERT OR IGNORE INTO asset_storage_roots VALUES(?,?)',(ident,path))
    def metadata(self,ident,value):
        with self.database.transaction() as con:con.execute('UPDATE assets SET sha256=?,mime=?,width=?,height=? WHERE id=?',(value['sha256'],value['mime'],value['width'],value['height'],ident))
