from backend.adapters.image_jobs import run

def register(context,legacy):
    def describe(body):
        model=body.get('_model') or {}
        return {'lane':'gpu' if model.get('gpu') else 'cpu','estimated_vram_mb':model.get('estimated_vram_mb',legacy.invoke('config')['gpu_free_floor_mib']) if model.get('gpu') else None,'estimate_source':'configured admission floor; advisory, not measured','tool':model.get('backend','pillow-cpu')}
    context.jobs.register('image_tools','process',run,prepare=lambda b:legacy.invoke('prepare_job',b),describe=describe,snapshot=lambda b:legacy.invoke('config'),safe_retry=True)
    legacy.invoke('bind_jobs',context.jobs)
