from backend.repositories.search import StructuredProvider
def register(context):
 context.search.register('characters',StructuredProvider(context.jobs.repository.database,'characters','character_manager','character','characters','name',"name||' '||tags||' '||notes||' '||description||' '||COALESCE((SELECT group_concat(name||' '||value,' ') FROM character_attributes WHERE character_id=characters.id),'')",filters={}))
