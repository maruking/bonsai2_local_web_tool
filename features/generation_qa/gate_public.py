"""Read-only saved QA contract; no image work or runtime recovery writes."""
def snapshot(service, ident):
    return service.get(ident)


def search(service, query):
    return service.repository.search(query)
