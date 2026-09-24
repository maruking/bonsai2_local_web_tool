"""Attach managed job copies using the Prompt public service and Asset service."""
import base64
from backend.public import prompts
from backend.public import workbench

def save_with_job(record, job=None):
    prompts.validate_prompt(record)
    if job is None:return prompts.save_prompt(record)
    record=dict(record,assets=[])
    original=workbench.read_job_asset(job['id'],'original')
    role='source_image' if job['kind']=='image' else 'source_text'
    source=prompts.store_source(original,job['original_extension'] if job['kind']=='image' else '.txt',role)
    name=source['relative_path'];record['assets'].append({'role':role,'path':name})
    if record.get('metadata',{}).get('source')=='Image → Video Prompt':
        record['metadata'].update(source_image=name,start_frame=name)
    if job['kind']=='image':
        ref=prompts.store_reference({'data':base64.b64encode(workbench.read_job_asset(job['id'],'normalized')).decode()})['reference']
        record['reference']=ref;record['assets'].append({'role':'reference_image','path':ref})
        if record.get('metadata',{}).get('source')=='Image → Video Prompt':record['metadata']['reference_image']=ref
    raw=workbench.read_job_asset(job['id'],'scores')
    if raw is not None:
        scores=prompts.store_source(raw,'.json','wd14_scores','derived')
        record['assets'].append({'role':'wd14_scores','path':scores['relative_path']})
    # Ready technical assets may remain unreferenced after business failure; the
    # reconciliation command reports them. Never delete a registered immutable file.
    return prompts.save_prompt(record)
