"""Saved QA evidence and IDs for a selected Asset; no QA execution."""
def for_asset(service, asset_id):
    with service.repository.database.connect() as con:
        rows=con.execute('SELECT id FROM generation_qa_runs WHERE source_asset_id=? ORDER BY updated DESC,id DESC LIMIT 100',(asset_id,)).fetchall()
    return dict(latest=service.repository.get(rows[0]['id']) if rows else None,ids=[r['id'] for r in rows])
