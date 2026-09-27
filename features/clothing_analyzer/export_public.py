"""Saved clothing analysis for one Asset; no inference or source read."""
def for_asset(service, asset_id):
    with service.repository.database.connect() as con:
        row=con.execute('SELECT id FROM clothing_analyses WHERE source_asset_id=? ORDER BY updated DESC,id DESC LIMIT 1',(asset_id,)).fetchone()
    return service.repository.get(row['id']) if row else None
