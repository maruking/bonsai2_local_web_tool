"""Workbench-owned job/preset and inference compatibility contract.
Runtime scheduling remains Stage 5 work. No paths in returned public metadata.
"""
def get_job(ident):
    import workbench
    return workbench.read_job(ident)
def create_job(body):
    import workbench
    return workbench.upload(body)
def save_job(job):
    import workbench
    return workbench.save_job(job)
def presets():
    import workbench
    return workbench.presets()
def read_job_asset(ident,role):
    import workbench
    job=workbench.read_job(ident)
    names={'original':'original'+job['original_extension'],'normalized':'image.png','scores':'wd14-raw.json'}
    path=workbench.job_dir(ident)/names[role]
    return path.read_bytes() if path.is_file() else None
def complete_job(manager,prompt,system,ident,max_tokens=768):
    import workbench
    return workbench.completion(manager,prompt,system,workbench.job_dir(ident)/'image.png',max_tokens=max_tokens)
def save_video_analysis(ident,analysis):
    import workbench
    with workbench.LOCK:
        job=workbench.read_job(ident);job['video_analysis']=analysis;workbench.save_job(job)
def complete_text(manager,prompt,system,max_tokens=768,*,response_schema=None,model_id=None):
    import workbench
    return workbench.completion(manager,prompt,system,max_tokens=max_tokens,response_schema=response_schema, **({'model_id': model_id} if model_id else {}))
def complete_image(manager,prompt,system,raw,max_tokens=768,*,response_schema=None,model_id=None):
    import workbench,tempfile
    from pathlib import Path
    from backend.services.storage import storage
    root=storage.root('temp');root.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(suffix='.png',dir=root,delete=False) as file:
        file.write(raw);path=Path(file.name)
    try:return workbench.completion(manager,prompt,system,path,max_tokens=max_tokens,response_schema=response_schema, **({'model_id': model_id} if model_id else {}))
    finally:path.unlink(missing_ok=True)
