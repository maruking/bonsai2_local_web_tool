"""Read-only source and saved ROI; no crop image is produced."""
def snapshot(service,ident):
    r=service.get(ident)
    return {k:r.get(k) for k in ('id','version','source_asset_id','source_sha256','plan','stale','changes')}
