"""One cached model location; no registry refresh, filesystem walk or hash."""
def snapshot(service, ident):
    with service.repository.database.connect() as con:
        row=con.execute('''SELECT l.id,l.model_id,l.filename,l.model_type,l.family,l.storage_code,l.relative_path,l.size,l.status,
               m.sha256,s.availability FROM model_locations l JOIN registry_models m ON m.id=l.model_id
               LEFT JOIN model_storage_state s ON s.code=l.storage_code WHERE l.id=?''',(ident,)).fetchone()
    if not row:raise ValueError('Cached model location not found')
    return dict(row)
