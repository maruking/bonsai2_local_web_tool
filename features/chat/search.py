from backend.repositories.search import StructuredProvider
def register(context):
 context.search.register('chats',StructuredProvider(context.jobs.repository.database,'chats','chat','internal_chat','chats','title',"title||' '||preset||' '||COALESCE((SELECT group_concat(content||' '||meta_json,' ') FROM messages WHERE chat_id=chats.id),'')",filters={'preset': 'preset'}))
