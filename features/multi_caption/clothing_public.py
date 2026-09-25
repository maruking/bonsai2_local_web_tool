"""Bounded reuse of saved same-asset captions; no worker or inference."""
def for_asset(service,asset_id):
    with service.repository.database.connect() as con:
        ids=[r[0] for r in con.execute('SELECT id FROM multi_caption_runs WHERE source_asset_id=? ORDER BY created DESC LIMIT 10',(asset_id,))]
    return [{k:r[k] for k in ('id','tags','outputs','status')} for r in (service.get(i) for i in ids)]
