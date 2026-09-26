"""Focused read-only discovery through the Image Tools public owner contract."""
import importlib.util

KINDS=('EXISTING_BG_REMOVE','REMBG','BIREFNET','SAM_BASED','MANUAL_ONLY')

def discover(owner,image_public):
    models=image_public.available(owner);u=next((m for m in models if m['engine']=='u2netp-onnx'),None);b=next((m for m in models if m['engine']=='birefnet-onnx'),None)
    def row(kind,model=None,status=None,reason=''):
        return dict(kind=kind,id=(model or {}).get('id'),engine=(model or {}).get('engine'),status=status or (model or {}).get('status','UNAVAILABLE'),reason=reason or (', '.join((model or {}).get('missing') or []) if model and model['status']!='AVAILABLE' else ''),execution=bool(model and model['status']=='AVAILABLE'))
    return [row('EXISTING_BG_REMOVE',u,reason='Image Tools U2Netp ONNX CPU worker' if u and u['status']=='AVAILABLE' else ''),
            row('REMBG',status='NOT_CONFIGURED' if importlib.util.find_spec('rembg') else 'UNAVAILABLE',reason='No configured rembg adapter/model; no download is attempted'),
            row('BIREFNET',b),
            row('SAM_BASED',status='NOT_CONFIGURED' if importlib.util.find_spec('segment_anything') else 'UNAVAILABLE',reason='No configured SAM adapter/model; no download is attempted'),
            row('MANUAL_ONLY',status='AVAILABLE',reason='Inspect source and request manual review; no removal execution')]

def executable(states):return [s for s in states if s['execution']]
