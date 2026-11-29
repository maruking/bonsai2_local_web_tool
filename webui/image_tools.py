"""Original-resolution CPU utilities and isolated, explicitly configured AI workers."""
import base64, io, json, re, subprocess, sys, threading, time, uuid, zipfile
from pathlib import Path
from backend.services.feature_config import FeatureConfig
from backend.services.storage import storage
from PIL import Image, ImageOps, features
from backend.services import uploads
from backend.services.assets import for_legacy
ASSET_DB=storage.root("shared_data")/"maru_workbench.db"
PROJECT=Path(__file__).resolve().parents[1]
ROOT=storage.root('model_runtime')
DATA=storage.root('image_tools')
LOCK=threading.RLock()
CONFIG=FeatureConfig('image_tools',legacy='utilities.json',keys=('max_upload_bytes', 'max_input_pixels', 'max_output_pixels', 'max_batch', 'storage_limit_bytes', 'gpu_free_floor_mib', 'upscalers', 'background_models'))
def config():return CONFIG.read()
def folder(ident):
    if not isinstance(ident,str) or not re.fullmatch(r'[a-f0-9]{32}',ident):raise ValueError('Invalid image/job ID')
    return DATA/ident
def load(ident):
    path=folder(ident)/'info.json'
    if not path.is_file():raise ValueError('Image/job not found')
    return json.loads(path.read_text(encoding='utf-8'))
def save(value):
    with LOCK:
        target=folder(value['id'])/'info.json';tmp=target.with_suffix('.tmp')
        tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(target)
def init():
    DATA.mkdir(parents=True,exist_ok=True)

def registry():
    cfg=config();models=[]
    for kind,key in [('upscale','upscalers'),('background','background_models')]:
        for m in cfg[key]:
            m=dict(m,kind=kind)
            if m['backend'] not in ('ncnn-vulkan','birefnet-onnx','u2netp-onnx'):raise ValueError('Unsupported configured image backend')
            m['gpu']=m['backend']=='ncnn-vulkan'
            if kind=='upscale':
                files=[ROOT/m['runtime'], ROOT/m['model_directory']/(m['model_name']+'.bin'),ROOT/m['model_directory']/(m['model_name']+'.param')]
            else:files=[ROOT/m['path']]
            m['missing']=[str(p) for p in files if not p.is_file()];m['ready']=not m['missing'];models.append(m)
    return {'models':models,'formats':['PNG','JPEG','WEBP']+(['AVIF'] if features.check('avif') else []),
        'limits':{k:cfg[k] for k in ('max_upload_bytes','max_input_pixels','max_output_pixels','max_batch')},
        'gpu_free_floor_mib':cfg['gpu_free_floor_mib']}
def upload(body):
    name=uploads.filename(body.get('name',''))
    if not isinstance(name,str) or not name or len(name)>240 or any(c in name for c in '/\\\x00'):raise ValueError('Invalid filename')
    cfg=config()
    raw=uploads.decode_base64(body.get('data',''),cfg['max_upload_bytes'])
    if not 0<len(raw)<=cfg['max_upload_bytes']:raise ValueError('Image upload limit: 24 MiB')
    im,media=uploads.decode_image(raw,uploads.UploadPolicy(cfg['max_upload_bytes'],cfg['max_input_pixels'],tuple(registry()['formats'])))
    fmt=media['format']
    with LOCK:
        if sum(p.stat().st_size for p in DATA.rglob('*') if p.is_file())+len(raw)+im.width*im.height*4>cfg['storage_limit_bytes']:raise ValueError('Image Tools storage full; archive old jobs')
        ident=uuid.uuid4().hex;f=folder(ident);f.mkdir()
        assets=for_legacy(ASSET_DB,image_tools=DATA)
        original_asset=assets.store_asset(raw,'image_tools','.bin',relative_path=ident+'/original.bin',source='image_tools',role='upload')
        encoded=io.BytesIO();im.save(encoded,format='PNG')
        assets.store_asset(encoded.getvalue(),'image_tools','.png',relative_path=ident+'/input.png',source='image_tools',role='normalized',kind='derived',parent_id=original_asset['id'])
        preview=uploads.preview(raw,uploads.UploadPolicy(cfg['max_upload_bytes'],cfg['max_input_pixels'],tuple(registry()['formats'])),900)
        assets.store_asset(preview,'image_tools','.png',relative_path=ident+'/preview.png',source='image_tools',role='preview',kind='derived',parent_id=original_asset['id'])
        item={'id':ident,'name':name,'width':im.width,'height':im.height,'input_format':fmt,'alpha':im.getextrema()[3][0]<255,'preview':'/api/images/file/'+ident+'/preview.png'}
        save(item);return item
def bounded_size(w,h):
    if not 1<=w<=16384 or not 1<=h<=16384 or w*h>config()['max_output_pixels']:raise ValueError('Output dimensions exceed 64MP / 16384px limit')
def cpu(image,body):
    im=image.copy();op=body['operation']
    if op=='crop':
        box=body.get('crop',[0,0,1,1])
        if not isinstance(box,list) or len(box)!=4:raise ValueError('Crop requires x, y, width, height fractions')
        x,y,w,h=map(float,box)
        if not (0<=x<1 and 0<=y<1 and 0<w<=1 and 0<h<=1 and x+w<=1.00001 and y+h<=1.00001):raise ValueError('Crop is outside the image')
        left,top=round(x*im.width),round(y*im.height);right,bottom=round((x+w)*im.width),round((y+h)*im.height)
        if right<=left or bottom<=top:raise ValueError('Crop is empty')
        im=im.crop((left,top,right,bottom))
    if op=='resize':
        w,h=int(body.get('width',0)),int(body.get('height',0));bounded_size(w,h)
        if body.get('aspect_lock',True):
            fit=body.get('fit','width')
            if fit=='contain':im.thumbnail((w,h),Image.Resampling.LANCZOS);return im
            h=max(1,round(w*im.height/im.width));bounded_size(w,h)
        im=im.resize((w,h),Image.Resampling.LANCZOS)
    return im
def encode(im,path,fmt,quality,background):
    if fmt=='JPEG':
        if not re.fullmatch(r'#[a-fA-F0-9]{6}',background):raise ValueError('JPEG background must be #RRGGBB')
        bg=Image.new('RGBA',im.size,background);bg.alpha_composite(im.convert('RGBA'));im=bg.convert('RGB')
    kw={'quality':quality} if fmt in ('JPEG','WEBP','AVIF') else {}
    im.save(path,format=fmt,**kw)
def prepare_job(body):
    ids=body.get('ids',[]);op=body.get('operation')
    if not isinstance(ids,list) or not 1<=len(ids)<=config()['max_batch'] or op not in ('resize','crop','convert','upscale','background'):raise ValueError('Select 1–20 images and a valid operation')
    for ident in ids:
        item=load(ident)
        if 'width' not in item:raise ValueError('Expected input image')
    model=None
    if op in ('upscale','background'):
        model=next((m for m in registry()['models'] if m['id']==body.get('model') and m['kind']==op),None)
        if not model:raise ValueError('Select a configured model')
        if not model['ready']:raise ValueError('モデルを配置してください: '+' / '.join(model['missing']))
    fmt=body.get('format','PNG');quality=int(body.get('quality',90))
    if fmt not in registry()['formats'] or not 1<=quality<=100:raise ValueError('Invalid format/quality')
    if op=='resize':bounded_size(int(body.get('width',0)),int(body.get('height',0)))
    if op=='upscale' and int(body.get('scale',4)) not in (2,4):raise ValueError('Scale must be 2 or 4')
    estimate=0
    for ident in ids:
        item=load(ident);w,h=item['width'],item['height']
        if op=='upscale':w*=model['native_scale'];h*=model['native_scale']
        elif op=='resize':
            w=int(body['width']);h=max(1,round(w*item['height']/item['width'])) if body.get('aspect_lock',True) else int(body['height'])
        bounded_size(w,h);estimate+=w*h*12 # output, temporary image, and ZIP overhead
    if sum(p.stat().st_size for p in DATA.rglob('*') if p.is_file())+estimate>config()['storage_limit_bytes']:raise ValueError('出力用の保存容量上限を超えます。古いJobを退避するか画像を小さくしてください。')
    return dict(body,_model=model)

_jobs=None
def bind_jobs(jobs):
    global _jobs
    _jobs=jobs
def submit(body,manager):
    if not _jobs:raise RuntimeError('Common Job Service unavailable')
    job=_jobs.submit('image_tools','process',body)
    return job_view(job['id'])
def job_view(ident):
    if _jobs:
        try:
            job=_jobs.repository.get(ident)
            result=job['result'] or dict(id=ident,operation=job['input'].get('operation'),total=len(job['input'].get('ids',[])),completed=0,outputs=[],errors=[])
            if (folder(ident)/'info.json').is_file():result=load(ident)|result if job['result'] else load(ident)
            result=dict(result,id=ident,status='complete' if job['status']=='succeeded' else job['status'],job_id=ident)
            if job['error']:result['error']=job['error']
            return result
        except ValueError:pass
    return load(ident)

def asset(path):
    match=re.fullmatch(r'/api/images/file/([a-f0-9]{32})/([\w.\-]+)',path)
    if not match:return None
    job=load(match[1]);name=match[2]
    allowed={'preview.png','input.png'} if 'width' in job else {'outputs.zip'}|{o['filename'] for o in job['outputs']}|{o.get('mask_url','').rsplit('/',1)[-1] for o in job['outputs']}
    if name not in allowed or not (folder(match[1])/name).is_file():raise ValueError('Output not found')
    mime={'.png':'image/png','.jpg':'image/jpeg','.webp':'image/webp','.avif':'image/avif','.zip':'application/zip'}[Path(name).suffix]
    return (folder(match[1])/name).read_bytes(),mime


# Owner: backend migration. Reason: preserve worker functions. Removal: Stage 4/5.
_dependencies = None

def bind_dependencies(dependencies):
    global _dependencies
    _dependencies = dependencies
