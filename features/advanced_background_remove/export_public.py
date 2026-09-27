"""Saved background removal outputs for a selected Asset."""
def for_asset(service, asset_id):
    with service.repository.database.connect() as con:
        row=con.execute('''SELECT id FROM background_remove_runs WHERE source_asset_id=? OR EXISTS
            (SELECT 1 FROM json_each(document_json,'$.results') WHERE json_extract(value,'$.output_asset_id')=?)
            ORDER BY updated DESC,id DESC LIMIT 1''',(asset_id,asset_id)).fetchone()
    return service.repository.get(row['id']) if row else None
