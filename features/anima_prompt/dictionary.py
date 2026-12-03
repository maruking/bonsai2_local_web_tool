"""Thin feature routes; dictionary operations never acquire a runtime lease."""
from urllib.parse import parse_qs
from backend.core.routing import Route
from backend.services.tag_dictionary import TagDictionary


def routes(context=None):
    service = TagDictionary()
    def search(body, params):
        query = parse_qs(params[0] or '')
        get = lambda key, default='': query.get(key, [default])[0]
        return service.search(get('q'), get('source'), get('category'), offset=int(get('offset', '0')))
    def ai_search(body,params):
        from backend.services.tag_search import semantic_search
        text=body.get('query','')
        if not isinstance(text,str) or not 1<=len(text.strip())<=6000:raise ValueError('検索文は1〜6000文字で入力してください。')
        source,category=body.get('source',''),body.get('category','')
        if not isinstance(source,str) or not isinstance(category,str):raise ValueError('Source/Categoryの指定が不正です。')
        if not service.pointer():raise ValueError('辞書が未構築です。')
        with context.runtime.lease(owner_job_id='tag_dictionary_search'):
            return semantic_search(text,context.chat.settings(),context.runtime.touch,source=source,category=category,dictionary=service)
    return [Route('GET', '/api/anima_prompt/dictionary/status', lambda b, p: service.status()),
            Route('POST','/api/anima_prompt/dictionary/search',ai_search),
            Route('GET', r'/api/anima_prompt/dictionary(?:\?([^#]*))?', search)]
