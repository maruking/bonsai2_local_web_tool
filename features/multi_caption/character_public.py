"""Existing result metadata only; no caption execution."""
def snapshot(service,ident):
    return service.get(ident)
