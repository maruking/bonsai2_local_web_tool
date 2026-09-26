from backend.core.routing import Route,Response
from backend.services.search import Query
from .service import Service,config,SCOPES
from .relations import Relations
from .colors import compare

def routes(context):
    s=Service(context.jobs.repository.database,context.jobs.assets,Relations(context.public_services,context.jobs.assets));context.public_services['color_recolor']=s;context.search.register('color_recolor',s.repository)
    def action(b,p):
        op=b.get('action')
        if op=='config':return dict(config(),scopes=SCOPES,dialects=s.relations.dialects())
        if op=='assets':return s.assets.list_assets(25,max(0,int(b.get('offset',0))))
        if op=='choices':return s.relations.choices(b)
        if op=='character':return dict(character=s.relations.character(b['id']),states=s.relations.call('character_manager','clothing_public','states',b['id'],b.get('offset',0)))
        if op=='get':return s.get(b['id'])
        if op=='search':return s.repository.search(Query.parse(b))
        if op=='compare':return compare(b['source'],b['target'],config())
        methods={'upload':s.upload,'prepare':s.prepare,'analyze':s.analyze,'save':s.save,'recipe':s.recipe,'save_prompt':s.save_prompt}
        if op in methods:return methods[op](b)
        raise ValueError('Unknown Color / Recolor action')
    return [Route('POST','/api/color_recolor',action,34_000_000),Route('GET',r'/api/color_recolor/asset/([a-f0-9]{32})',lambda b,p:Response(None,media=s.assets.file_path(p[0])))]
