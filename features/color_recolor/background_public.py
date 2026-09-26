"""Read-only B-8 source/ROI/recipe contract for background work."""
def snapshot(service,ident):
    r=service.get(ident)
    return {k:r.get(k) for k in ('id','version','source_asset_id','source_sha256','region','recipe','stale','changes')}
