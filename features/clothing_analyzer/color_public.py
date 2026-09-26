"""Read-only saved clothing context for palette analysis."""
def snapshot(service,ident):
    r=service.repository.get(ident)
    return {k:r.get(k) for k in ('id','version','source_asset_id','source_sha256','items','character','state','reference_ids','relations')}
