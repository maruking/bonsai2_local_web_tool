"""Image Tools-owned public contract for its configured background worker."""
import importlib.util,sys
from backend.services.tool_process import tools
from backend.services.assets import for_legacy

def available(service):
    models=[m for m in service.invoke('registry')['models'] if m['kind']=='background']
    runtime=importlib.util.find_spec('onnxruntime') is not None
    return [dict(id=m['id'],label=m['label'],engine=m['backend'],status='AVAILABLE' if m['ready'] and runtime else 'NOT_CONFIGURED' if not m['ready'] else 'UNAVAILABLE',missing=m['missing'],cpu=True) for m in models]

def run(service,model_id,source_path,result_path,mask_path):
    found=next((m for m in available(service) if m['id']==model_id),None)
    if not found or found['status']!='AVAILABLE':raise ValueError('Image Tools background backend unavailable')
    config=next(m for m in service.invoke('registry')['models'] if m['id']==model_id and m['kind']=='background')
    # The registry owns the configured model path; this adapter uses the same worker as Image Tools.
    import image_tools as images
    model=(images.ROOT/config['path']).resolve()
    if not model.is_file():raise ValueError('Configured background model missing')
    output=tools.run([sys.executable,str(images.PROJECT/'webui/background_worker.py'),str(model),str(source_path),str(result_path),str(mask_path),config['backend']])
    import json
    return json.loads(output['stdout'])

def source(service,image_id):
    item=service.invoke('load',image_id)
    if 'width' not in item:raise ValueError('Select an Image Tools source image')
    import image_tools as images
    ident=for_legacy(images.ASSET_DB,image_tools=images.DATA).find_registered('image_tools',image_id+'/input.png')
    if not ident:raise ValueError('Normalized Image Tools source Asset missing')
    return dict(asset_id=ident)
