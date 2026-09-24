"""Prompt Library public service. Legacy implementation stays behind this contract."""
def save_prompt(record):
    import prompt_library
    return prompt_library.save(record)
def get_prompt(ident):
    import prompt_library
    return prompt_library.get(ident)
def search_prompts(filters=None):
    import prompt_library
    return prompt_library.search(filters or {})
def create_version(ident, expected_version, changes):
    record=get_prompt(ident)
    record.update(changes);record['id']=ident;record['version']=expected_version
    return save_prompt(record)
def validate_prompt(record):
    import prompt_library
    return prompt_library.clean(record)
def store_reference(body):
    import prompt_library
    return prompt_library.reference(body)
def store_source(raw, suffix, role, kind='original'):
    import prompt_library
    return prompt_library.assets_service().store_asset(raw,'prompt_assets',suffix,source='prompt_library',role=role,kind=kind)

def get_versions(ident):
    import prompt_library
    return prompt_library.action({"action":"history","id":ident})
