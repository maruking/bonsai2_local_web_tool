"""Validated saved plans for Image Tools; never executes a crop."""
def plan(service,ident):return service.handoff(ident)
