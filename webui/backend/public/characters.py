"""Character-owned public metadata contract; provenance remains authoritative here."""
def get_character_profile(ident):
    import character_manager
    return character_manager.all_for(ident)
def get_reference(reference_id, character_id=None):
    relation=resolve_character(character_id,reference_id)
    return next(r for r in get_character_profile(relation['character_id'])['references'] if r['id']==reference_id)
def get_locked_attributes(ident):
    return [a for a in get_character_profile(ident)['attributes'] if a['lock_state']=='LOCK' and a['value']]
def resolve_character(character_id=None, reference_id=None):
    import character_manager
    return character_manager.prompt_relation(character_id,reference_id)
def reference_job(character_id,reference_id):
    import character_manager
    return character_manager.reference_job(character_id,reference_id)

def list_characters(limit=-1,offset=0,query=""):
    import character_manager
    return character_manager.list_characters(limit,offset,query)
