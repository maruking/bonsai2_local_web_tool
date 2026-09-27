"""Saved crop plan for one Asset; no image processing."""
def for_asset(service, asset_id):
    with service.repository.database.connect() as con:
        row=con.execute('SELECT id FROM composition_runs WHERE source_asset_id=? ORDER BY updated DESC,id DESC LIMIT 1',(asset_id,)).fetchone()
    return service.repository.get(row['id']) if row else None
