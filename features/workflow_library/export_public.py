"""Cached workflow metadata only; never opens the Workflow JSON."""
def snapshot(public, ident):
    with public.service.repository.database.connect() as con:
        row=con.execute('SELECT id,name,filename,sha256,workflow_type,category,status,last_parsed FROM workflows WHERE id=?',(ident,)).fetchone()
        if not row:raise ValueError('Cached Workflow not found')
        models=[dict(r) for r in con.execute('SELECT type,raw_filename,model_registry_id FROM workflow_models WHERE workflow_id=? ORDER BY id',(ident,))]
    return dict(dict(row),models=models)
