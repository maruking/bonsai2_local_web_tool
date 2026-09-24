from backend.repositories.search import StructuredProvider
def register(context):
 context.search.register('prompts',StructuredProvider(context.jobs.repository.database,'prompts','prompt_library','prompt','prompts','title',"title||' '||prompt||' '||negative_prompt||' '||tags||' '||model||' '||model_type||' '||text_encoders||' '||memo||' '||analysis",filters={'model': 'model', 'type': 'type'}))
