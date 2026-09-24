from backend.core.routing import Route
def routes(context):
 return [Route('POST','/api/global_search',lambda b,p:context.search.search(b))]
