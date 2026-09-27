"""Find an explicitly registered Character Reference from cached Asset metadata."""
def for_asset(service, asset):
    if asset['root_id']!='characters':return None
    with service.repository.database.connect() as con:
        row=con.execute('SELECT character_id,id FROM character_references WHERE asset=? ORDER BY created_at DESC LIMIT 1',(asset['relative_path'],)).fetchone()
    if not row:return None
    character=service.get(row['character_id'],False)
    reference=next((r for r in character['references'] if r['id']==row['id']),None)
    return dict(character=character,reference=reference) if reference else None
