"""character_manager-owned SQL. Sessions retain atomic multi-statement feature operations."""
from contextlib import contextmanager
import json
class CharacterRepository:
    def __init__(self, database):self.database=database
    @contextmanager
    def session(self, write=False):
        with (self.database.transaction() if write else self.database.connect()) as con:yield Session(con)
class Session:
    def __init__(self, con):self._con=con
    def get_character(self, params=()):
        return self._con.execute('SELECT * FROM characters WHERE id=?', params)

    def touch(self, params=()):
        return self._con.execute('UPDATE characters SET updated_at=? WHERE id=?', params)

    def attributes(self, params=()):
        return self._con.execute('SELECT * FROM character_attributes WHERE character_id=? ORDER BY category,name', params)

    def references(self, params=()):
        return self._con.execute('SELECT * FROM character_references WHERE character_id=? ORDER BY created_at', params)

    def methods(self, params=()):
        return self._con.execute('SELECT * FROM character_methods WHERE character_id=? ORDER BY name', params)

    def dataset_items(self, params=()):
        return self._con.execute('SELECT * FROM character_dataset_items WHERE character_id=?', params)

    def list_ids(self, limit=50, offset=0, query=""):
        return self._con.execute("SELECT id FROM characters WHERE instr(lower(name||' '||tags||' '||notes||' '||description||' '||COALESCE((SELECT group_concat(name||' '||value,' ') FROM character_attributes WHERE character_id=characters.id),'')),lower(?))>0 ORDER BY updated_at DESC,id LIMIT ? OFFSET ?", (query,min(200,max(1,int(limit))),max(0,int(offset))))

    def reference_owner(self, params=()):
        return self._con.execute('SELECT character_id FROM character_references WHERE id=?', params)

    def save_get_character(self, params=()):
        return self._con.execute('UPDATE characters SET name=?,description=?,tags=?,notes=?,updated_at=? WHERE id=?', params)

    def insert_character(self, params=()):
        return self._con.execute('INSERT INTO characters VALUES(?,?,?,?,?,?,?,?)', params)

    def insert_method(self, params=()):
        return self._con.execute('INSERT INTO character_methods VALUES(?,?,?,?,?,?,?,?,?,?)', params)

    def put_attribute(self, params=()):
        return self._con.execute('INSERT OR REPLACE INTO character_attributes VALUES(?,?,?,?,?,?,?,?,?)', params)

    def find_attribute(self, params=()):
        return self._con.execute('SELECT id FROM character_attributes WHERE character_id=? AND category=? AND name=? COLLATE NOCASE', params)

    def insert_reference(self, params=()):
        return self._con.execute('INSERT INTO character_references VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', params)

    def set_main_reference(self, params=()):
        return self._con.execute('UPDATE characters SET main_reference_id=? WHERE id=?', params)

    def main_reference(self, params=()):
        return self._con.execute('SELECT main_reference_id FROM characters WHERE id=?', params)

    def set_main(self, params=()):
        return self._con.execute('UPDATE characters SET main_reference_id=? WHERE id=?', params)

    def get_reference(self, params=()):
        return self._con.execute('SELECT * FROM character_references WHERE id=? AND character_id=?', params)

    def update_reference(self, updates, reference_id):
        allowed={'type','view_angle','framing','body_coverage','expression','clothing','source_workflow','source_model','prompt','notes','dataset_include','asset'}
        if not set(updates)<=allowed:raise ValueError('Invalid reference fields')
        return self._con.execute('UPDATE character_references SET '+','.join(k+'=?' for k in updates)+' WHERE id=?',(*updates.values(),reference_id))

    def put_method(self, params=()):
        return self._con.execute('INSERT OR REPLACE INTO character_methods VALUES(?,?,?,?,?,?,?,?,?,?)', params)

    def find_method(self, params=()):
        return self._con.execute('SELECT id FROM character_methods WHERE character_id=? AND name=?', params)

    def insert_analysis(self, params=()):
        return self._con.execute('INSERT INTO character_analyses VALUES(?,?,?,?,?,?)', params)

    def get_analysis(self, params=()):
        return self._con.execute('SELECT * FROM character_analyses WHERE id=? AND character_id=?', params)

    def attribute_source(self, params=()):
        return self._con.execute('SELECT source FROM character_attributes WHERE character_id=? AND category=? AND name=? COLLATE NOCASE', params)

    def has_reference_asset(self, params=()):
        return self._con.execute('SELECT 1 FROM character_references WHERE asset=?', params)
