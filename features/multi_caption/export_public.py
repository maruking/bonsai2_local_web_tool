"""Saved caption evidence for one Asset; no engine execution."""
def for_asset(service, asset_id):
    with service.repository.database.connect() as con:
        row=con.execute('SELECT id FROM multi_caption_runs WHERE source_asset_id=? ORDER BY updated DESC,id DESC LIMIT 1',(asset_id,)).fetchone()
    return service.repository.get(row['id']) if row else None

def by_id(service, ident):
    """Saved normalized intermediate only; never start an engine."""
    return service.repository.get(ident)
