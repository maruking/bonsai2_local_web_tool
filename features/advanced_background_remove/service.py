import json,tempfile,time
from pathlib import Path
from PIL import Image
from backend.core.config import PROJECT
from backend.services import uploads
from .repository import Repository
from .relations import cautions
from .discovery import discover,executable
from .characteristics import analyze as characteristics
from .recommendation import recommend
from .quality import metrics,edge_zoom,png

def config():return json.loads((PROJECT/'config/features/advanced_background_remove.json').read_text(encoding='utf-8'))
def clean_text(value,limit=8000):
    if not isinstance(value,str) or len(value)>limit:raise ValueError('Invalid or oversized notes')
    return value

class Service:
    def __init__(self,database,assets,relations,image_owner,image_public):self.repository=Repository(database);self.assets=assets;self.relations=relations;self.image_owner=image_owner;self.image_public=image_public
    def policy(self):c=config();return uploads.UploadPolicy(c['max_upload_bytes'],c['max_input_pixels'])
    def backends(self):return discover(self.image_owner,self.image_public)
    def source(self,ident):
        a=self.assets.get_metadata(ident)
        if a['status']!='ready' or a['mime'] not in ('image/png','image/jpeg','image/webp'):raise ValueError('Select PNG/JPEG/WebP Asset')
        return dict(id=ident,filename=Path(a['relative_path']).name,sha256=a['sha256'],url='/api/advanced_background_remove/asset/'+ident)
    def upload(self,b):
        name=uploads.filename(b.get('name'));raw=uploads.decode_base64(b.get('data'),self.policy().max_bytes);_,meta=uploads.decode_image(raw,self.policy())
        a=self.assets.store_asset(raw,'project_data',{'PNG':'.png','JPEG':'.jpg','WEBP':'.webp'}[meta['format']],source='advanced_background:'+name)
        return dict(self.source(a['id']),filename=name)
    def _region(self,b,context,source,size):
        mode=b.get('region_mode','WHOLE_IMAGE')
        if mode=='WHOLE_IMAGE':return dict(mode=mode,source='WHOLE_IMAGE',pixel_bounds=dict(left=0,top=0,right=size[0],bottom=size[1],width=size[0],height=size[1]),normalized_bounds=dict(x=0,y=0,width=1,height=1))
        if mode=='CROP_PLAN':
            c=context.get('crop');p=(c or {}).get('plan')
            if not p or c.get('stale') or p['source_sha256']!=source['sha256'] or p['source_size']!=size:raise ValueError('Choose a current saved Crop Plan for this image')
            return dict(mode=mode,source='CROP_PLAN',pixel_bounds=p['pixel_bounds'],normalized_bounds=p['normalized_bounds'])
        if mode=='COLOR_REGION':
            c=context.get('color');r=(c or {}).get('region')
            if not r or c.get('stale') or c['source_sha256']!=source['sha256']:raise ValueError('Choose a current saved Color Analysis for this image')
            p=r['pixel_bounds']
            if p['right']>size[0] or p['bottom']>size[1]:raise ValueError('Saved Color region no longer fits the image')
            return dict(mode=mode,source=r['source'],pixel_bounds=p,normalized_bounds=r['normalized_bounds'])
        raise ValueError('Unknown region mode')
    def _image(self,ident,region):
        im,_=uploads.decode_image(self.assets.read_bytes(ident),self.policy());p=region['pixel_bounds']
        if p['left']==0 and p['top']==0 and p['right']==im.width and p['bottom']==im.height:return im
        return im.crop((p['left'],p['top'],p['right'],p['bottom']))
    def prepare(self,b):
        ident=self.relations.resolve(b);source=self.source(ident);context=self.relations.context(b,ident);im,_=uploads.decode_image(self.assets.read_bytes(ident),self.policy())
        region=self._region(b,context,source,list(im.size));selected=im.crop(tuple(region['pixel_bounds'][k] for k in ('left','top','right','bottom')))
        properties=characteristics(selected,config());states=self.backends();advice=recommend(properties,states)
        return dict(source=source,size=list(im.size),context=context,region=region,characteristics=properties,backends=states,recommendation=advice,cautions=cautions(context))
    def analyze(self,b):
        p=self.prepare(b);keys=('source_kind','source_id','source_asset_id','character_id','clothing_id','crop_id','color_id','qa_id','gate_id','prompt_id')
        return self.repository.create(dict(source_asset_id=p['source']['id'],source_sha256=p['source']['sha256'],filename=uploads.filename(b.get('filename') or p['source']['filename']),size=p['size'],context_input={k:b[k] for k in keys if k in b},context=p['context'],region=p['region'],characteristics=p['characteristics'],backends=p['backends'],recommendation=p['recommendation'],cautions=p['cautions'],results=[],notes='',analyzer_version=config()['version']))
    def get(self,ident):
        r=self.repository.get(ident);changes=[]
        try:
            if self.assets.get_metadata(r['source_asset_id'])['sha256']!=r['source_sha256']:changes.append('Source Asset cached SHA changed')
            current=self.relations.context(r['context_input'],r['source_asset_id'])
            if current!=r['context']:changes.append('Related Character / Clothing / Crop / Color / QA / Gate / Prompt changed')
        except ValueError as e:changes.append(str(e));current=None
        states=self.backends()
        for s in r['backends']:
            new=next((n for n in states if n['kind']==s['kind']),None)
            if new and (s['status'],s['id'],s['engine'])!=(new['status'],new['id'],new['engine']):changes.append(s['kind']+' backend definition/status changed')
        if r['analyzer_version']!=config()['version']:changes.append('Feature rules changed')
        return dict(r,stale=bool(changes),changes=changes,current_context=current,current_backends=states)
    def prepare_job(self,b):
        r=self.get(b['run_id'])
        if r['stale']:raise ValueError('STALE source or context; analyze again before execution')
        mode=b.get('mode')
        if mode not in ('recommended','selected','compare'):raise ValueError('Choose recommended, selected or compare')
        states=executable(r['current_backends']);allowed={s['kind']:s for s in states}
        if mode=='recommended':kinds=[r['recommendation']['recommended']]
        elif mode=='selected':kinds=[b.get('backend')]
        else:kinds=b.get('backends')
        if not isinstance(kinds,list) or not kinds or len(kinds)>config()['max_compare'] or (mode=='compare' and len(kinds)<2) or len(set(kinds))!=len(kinds):raise ValueError('Select distinct available backends (compare: 2–3)')
        if any(k not in allowed for k in kinds):raise ValueError('Backend is not available for execution')
        if len({allowed[k]['engine'] for k in kinds})!=len(kinds):raise ValueError('Compare requires distinct execution engines')
        return dict(run_id=r['id'],source_sha256=r['source_sha256'],mode=mode,backends=[allowed[k] for k in kinds])
    def run(self,ctx,b):
        r=self.get(b['run_id']);ctx.check()
        if r['source_sha256']!=b['source_sha256'] or self.assets.get_metadata(r['source_asset_id'])['sha256']!=b['source_sha256']:raise ValueError('Source cached SHA changed before execution')
        selected=self._image(r['source_asset_id'],r['region']);entries=[];temp=self.assets.storage.root('temp');temp.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='bg-'+ctx.id+'-',dir=temp) as directory:
            directory=Path(directory);source=directory/'source.png';selected.save(source,format='PNG')
            for index,backend in enumerate(b['backends']):
                ctx.check();now=next((s for s in executable(self.backends()) if s['kind']==backend['kind'] and s['id']==backend['id'] and s['engine']==backend['engine']),None)
                if now is None:raise ValueError('Backend definition changed before execution')
                result=directory/f'result-{index}.png';mask=directory/f'alpha-{index}.png';start=time.perf_counter()
                telemetry=self.image_public.run(self.image_owner,backend['id'],source,result,mask);ctx.check()
                with Image.open(result) as loaded:im=loaded.convert('RGBA')
                if im.size!=selected.size:raise ValueError('Background worker returned wrong dimensions')
                quality=metrics(im);edge=edge_zoom(im)
                output=self.assets.store_asset(result.read_bytes(),'project_data','.png',source=ctx.id,role='background_result',kind='derived',parent_id=r['source_asset_id']);ctx.output(output,'background_result')
                matte=self.assets.store_asset(mask.read_bytes(),'project_data','.png',source=ctx.id,role='alpha_preview',kind='derived',parent_id=r['source_asset_id']);ctx.output(matte,'alpha_preview')
                zoom=self.assets.store_asset(png(edge),'project_data','.png',source=ctx.id,role='edge_preview',kind='derived',parent_id=r['source_asset_id']);ctx.output(zoom,'edge_preview')
                entry=dict(id=output['id'],backend_kind=backend['kind'],backend_id=backend['id'],engine=backend['engine'],backend_status=backend['status'],output_asset_id=output['id'],output_sha256=output['sha256'],mask_asset_id=matte['id'],edge_asset_id=zoom['id'],seconds=round(time.perf_counter()-start,3),metrics=quality,telemetry=telemetry,review_status='UNREVIEWED',notes='',preferred=False,character_relation=None,created=time.time(),job_id=ctx.id,region=r['region'])
                self.repository.append(r['id'],entry);entries.append(entry);ctx.progress((index+1)/len(b['backends'])*100,f'{index+1} / {len(b["backends"])} background results')
        return dict(run_id=r['id'],results=entries,mode=b['mode'])
    def review(self,b):
        r=self.repository.get(b['id']);ident=b.get('result_id');entry=next((e for e in r['results'] if e['id']==ident),None)
        if not entry:raise ValueError('Select a saved result')
        status=b.get('status',entry['review_status'])
        if status not in ('UNREVIEWED','PASS','REVIEW','REJECT'):raise ValueError('Unknown review status')
        relation=b.get('character_relation',entry.get('character_relation'))
        if relation:
            c=self.relations.character(relation.get('character_id'))
            if not c:raise ValueError('Character unavailable')
            if relation.get('use') not in ('clean reference','portrait cutout','full-body cutout','clothing-only asset'):raise ValueError('Unknown Character use')
            relation=dict(character_id=c['id'],name=c['name'],use=relation['use'],asset_id=entry['output_asset_id'])
        updated=[]
        for e in r['results']:
            item=dict(e)
            if e['id']==ident:item.update(review_status=status,notes=clean_text(b.get('notes',entry['notes'])),character_relation=relation,preferred=bool(b.get('preferred',entry['preferred'])))
            elif b.get('preferred'):item['preferred']=False
            updated.append(item)
        return self.repository.update(r['id'],b['version'],dict(results=updated,notes=clean_text(b.get('run_notes',r['notes']))))
