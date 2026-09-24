from backend.core.routing import Route
def routes(context):
 return [Route('POST','/api/global_search',lambda b,p:context.search.search(b)),
         Route('GET','/api/global_search/providers',lambda b,p:sorted(context.search.providers))]
