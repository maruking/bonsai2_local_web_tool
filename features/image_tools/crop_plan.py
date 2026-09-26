"""Image Tools-owned explicit execution of a saved crop plan, reusing its CPU crop."""
import io,math,time
from importlib import import_module
from backend.services import uploads

class CropPlans:
    def __init__(self,context,legacy):self.context=context;self.legacy=legacy;self.assets=context.jobs.assets
    def get(self,ident):
        service=self.context.public_services.get('composition_crop')
        if service is None:raise ValueError('Composition / Crop unavailable')
        public=import_module(type(service).__module__.rsplit('.',1)[0]+'.crop_public')
        return public.plan(service,ident)
    def prepare(self,b):
        plan=self.get(b['plan_id'])
        if plan['version']!=b['version']:raise ValueError('Crop Plan changed; reopen in Image Tools')
        crop=b.get('crop') or [plan['normalized_bounds'][k] for k in ('x','y','width','height')]
        if not isinstance(crop,list) or len(crop)!=4 or any(type(v) not in (float,int) or not math.isfinite(v) for v in crop):raise ValueError('Invalid crop coordinates')
        x,y,w,h=crop;sw,sh=plan['source_size']
        if not (0<=x<1 and 0<=y<1 and w>0 and h>0 and x+w<=1.000001 and y+h<=1.000001 and round(w*sw)>=16 and round(h*sh)>=16):raise ValueError('Crop outside source or below 16 pixels')
        return dict(plan=plan,crop=crop,operation='crop',ids=[plan['source_asset_id']])
    def run(self,ctx,b):
        plan=b['plan'];ident=plan['source_asset_id'];start=time.perf_counter();ctx.check()
        if self.assets.get_metadata(ident)['sha256']!=plan['source_sha256']:raise ValueError('STALE source; analyze again')
        cfg=self.legacy.invoke('config');im,_=uploads.decode_image(self.assets.read_bytes(ident),uploads.UploadPolicy(cfg['max_upload_bytes'],cfg['max_input_pixels']))
        if list(im.size)!=plan['source_size']:raise ValueError('Source dimensions changed')
        cropped=self.legacy.invoke('cpu',im,dict(operation='crop',crop=b['crop']));ctx.check()
        buffer=io.BytesIO();cropped.save(buffer,format='PNG');a=self.assets.store_asset(buffer.getvalue(),'project_data','.png',source=ctx.id,role='image_output',kind='derived',parent_id=ident);ctx.output(a,'image_output')
        out=dict(input=plan['filename'],filename='crop-'+a['id']+'.png',format='PNG',original_resolution=list(im.size),output_resolution=list(cropped.size),seconds=time.perf_counter()-start,asset_id=a['id'],url='/api/images/asset/'+a['id'])
        return dict(id=ctx.id,status='complete',operation='crop',total=1,completed=1,outputs=[out],errors=[],zip_url=None,source_asset_id=ident,crop_plan=plan['run_id'],target_resolution=plan['target_resolution'],resize_executed=False)
