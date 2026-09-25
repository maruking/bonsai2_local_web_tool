"""Saved Character-linked history; no QA/Gate rerun."""
def history(service,cid,offset=0):
    return service.repository.character_history(cid,offset)

def snapshot(service,ident):
    return service.repository.get(ident)
