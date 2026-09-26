"""Saved clothing context for crop warnings; no analysis or segmentation."""
def snapshot(service,ident):
    r=service.repository.get(ident)
    return {k:r[k] for k in ('id','version','source_asset_id','source_sha256','items','character','reference_ids')}
