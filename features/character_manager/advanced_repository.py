"""Character-owned additive metadata; preserves all legacy rows and assets."""
import json
import datetime

REFERENCE_DEFAULTS = dict(style='', quality_status='UNREVIEWED', sheet_type='', included_views=[],
                         sheet_slots=[], parent_reference_ids=[], include_lora=False, include_faceswap=False,
                         include_synthetic=False, caption='', tags=[], sidecar={}, multi_caption_id='',
                         workflow_id='', model_id='', prompt_id='', qa_id='', gate_id='')
PREFERENCES = dict(preferred_references={})


class Repository:
    def __init__(self, database): self.database = database

    def details(self, cid):
        with self.database.connect() as con:
            refs = {r['reference_id']: dict(json.loads(r['metadata_json']), version=r['version']) for r in con.execute('SELECT * FROM character_reference_details WHERE character_id=?', (cid,))}
            row = con.execute('SELECT * FROM character_preferences WHERE character_id=?', (cid,)).fetchone()
        return refs, dict(json.loads(row['metadata_json']), version=row['version']) if row else dict(PREFERENCES, version=0)

    def save(self, cid, rid, value, version):
        table, key, ident = ('character_reference_details', 'reference_id', rid) if rid else ('character_preferences', 'character_id', cid)
        with self.database.transaction() as con:
            if not con.execute('SELECT 1 FROM characters WHERE id=?', (cid,)).fetchone(): raise ValueError('Character not found')
            if rid and not con.execute('SELECT 1 FROM character_references WHERE id=? AND character_id=?', (rid,cid)).fetchone(): raise ValueError('Reference not found')
            old = con.execute(f'SELECT version FROM {table} WHERE {key}=?', (ident,)).fetchone()
            if (old['version'] if old else 0) != version: raise ValueError('Metadata changed; reopen before saving')
            value=dict(value,updated_at=datetime.datetime.now(datetime.timezone.utc).isoformat())
            raw = json.dumps(value, ensure_ascii=False, allow_nan=False)
            if old: con.execute(f'UPDATE {table} SET metadata_json=?,version=version+1 WHERE {key}=?', (raw,ident))
            elif rid: con.execute('INSERT INTO character_reference_details VALUES(?,?,?,1)', (rid,cid,raw))
            else: con.execute('INSERT INTO character_preferences VALUES(?,?,1)', (cid,raw))

    def asset_id(self, assets, relative):
        return assets.find_registered('characters', relative)
