"""One persistent Job per image; completed engine outputs survive sibling failures."""
import base64
import json
import math
from pathlib import Path
import time
from backend.public import prompts
from backend.services import uploads
from backend.services.job_context import JobCancelled,JobInterrupted
from .normalization import merge,VARIANTS
from .repository import Repository


class Service:
    def __init__(self, database, assets, engines):
        self.repository=Repository(database)
        self.assets=assets
        self.engines=engines

    def policy(self):
        cfg=self.engines.settings()
        return uploads.UploadPolicy(cfg['max_image_bytes'],cfg['max_image_pixels'])

    def source(self, ident):
        meta=self.assets.get_metadata(ident)
        if meta['status']!='ready' or meta['mime'] not in ('image/png','image/jpeg','image/webp'):raise ValueError('Select a ready PNG/JPEG/WEBP asset')
        if self.assets.file_path(ident).stat().st_size>self.policy().max_bytes:raise ValueError('Source exceeds 8 MiB')
        if (meta.get('width') or 0)*(meta.get('height') or 0)>self.policy().max_pixels:raise ValueError('Source exceeds pixel limit')
        return dict(id=ident,filename=Path(meta['relative_path']).name,url='/api/multi_caption/asset/'+ident)

    def upload(self, body):
        name=uploads.filename(body.get('name'))
        raw=uploads.decode_base64(body.get('data'),self.policy().max_bytes)
        _,meta=uploads.decode_image(raw,self.policy())
        suffix={'PNG':'.png','JPEG':'.jpg','WEBP':'.webp'}[meta['format']]
        asset=self.assets.store_asset(raw,'project_data',suffix,relative_path=None,source='multi_caption:'+name)
        return dict(self.source(asset['id']),filename=name)

    def prepare(self, body):
        source=self.source(body.get('source_asset_id'))
        availability={e['id']:e for e in self.engines.availability()}
        selected=[key for key,e in availability.items() if e['status']=='AVAILABLE'] if body.get('mode')=='all' else body.get('engines')
        if not isinstance(selected,list) or not selected or len(selected)>4 or len(set(selected))!=len(selected):raise ValueError('Select one or more available engines')
        if any(e not in availability or availability[e]['status']!='AVAILABLE' for e in selected):raise ValueError('Selected engine is unavailable; refresh engine status')
        options={key:float(body.get(key,self.engines.settings()[key])) for key in ('general_threshold','character_threshold')}
        if any(not math.isfinite(v) or not 0<=v<=1 for v in options.values()):raise ValueError('Thresholds must be between 0 and 1')
        return dict(source_asset_id=source['id'],filename=uploads.filename(body.get('filename') or source['filename']),engines=selected,**options)

    def run(self, ctx, body):
        preview=uploads.preview(self.assets.read_bytes(body['source_asset_id']),self.policy())
        asset=self.assets.store_asset(preview,'project_data','.png',source=ctx.id,role='preview',kind='derived',parent_id=body['source_asset_id'])
        self.repository.create(ctx.id,body,asset['id'])
        status='SUCCEEDED'
        try:
            for index,engine in enumerate(body['engines']):
                ctx.check();ctx.progress(index/len(body['engines']),engine+' processing')
                self.repository.engine(ctx.id,engine,'RUNNING')
                started=time.monotonic()
                try:
                    raw=self.engines.run(engine,self.assets.file_path(asset['id']),{k:body[k] for k in ('general_threshold','character_threshold')})
                    ctx.check()
                    output=self.assets.store_asset(json.dumps(raw,ensure_ascii=False).encode(),'project_data','.json',source=ctx.id,role='engine_output',kind='derived')
                    self.repository.engine(ctx.id,engine,'SUCCEEDED',raw,output['id'],duration=time.monotonic()-started)
                except (JobCancelled,JobInterrupted):raise
                except Exception as exc:
                    self.repository.engine(ctx.id,engine,'ERROR',error=str(exc)[:2000],duration=time.monotonic()-started)
            rows=self.repository.get(ctx.id)['engines']
            successes=sum(r['status']=='SUCCEEDED' for r in rows)
            status='SUCCEEDED' if successes==len(rows) else 'PARTIAL' if successes else 'ERROR'
        except (JobCancelled,JobInterrupted) as exc:
            status='CANCELLED' if isinstance(exc,JobCancelled) else 'INTERRUPTED'
            raise
        finally:
            normalized,outputs=merge(self.repository.get(ctx.id)['engines'])
            self.repository.finish(ctx.id,status,normalized,outputs)
        return dict(run_id=ctx.id,status=status)

    def get(self, ident, jobs=None):
        record=self.repository.get(ident)
        if record['status']=='RUNNING' and jobs:
            job=jobs.get(ident)
            if job['status'] in ('cancelled','interrupted','failed'):
                normalized,outputs=merge(record['engines'])
                self.repository.finish(ident,job['status'].upper(),normalized,outputs)
                record=self.repository.get(ident)
        return record

    def save_session(self, body):
        record=self.repository.get(body['id'])
        outputs=body.get('outputs',record['outputs'])
        if not isinstance(outputs,dict) or set(outputs)!=set(record['outputs']) or any(not isinstance(v,str) or len(v)>40000 for v in outputs.values()):raise ValueError('Invalid edited outputs')
        values=dict(outputs=outputs)
        for key,limit in [('notes',10000),('character_id',200),('workflow_id',200)]:
            value=body.get(key,record[key])
            if not isinstance(value,str) or len(value)>limit:raise ValueError('Invalid '+key)
            values[key]=value
        tags=body.get('tags',record['tags'])
        if not isinstance(tags,list) or len(tags)>100 or any(not isinstance(t,str) or len(t)>100 for t in tags):raise ValueError('Invalid tags')
        values['tags']=tags
        return self.repository.edit(record['id'],int(body['version']),values)

    def remerge(self, body):
        record=self.repository.get(body['id'])
        _,outputs=merge(record['engines'])
        return self.save_session(dict(body,outputs=outputs))

    def save_prompts(self, body):
        variants=body.get('variants',[])
        if not isinstance(variants,list) or not variants or any(v not in VARIANTS for v in variants) or len(set(variants))!=len(variants):raise ValueError('Invalid variants')
        record=self.save_session(body)  # Save the exact current editor values first.
        raw=self.assets.read_bytes(record['source_asset_id'])
        mime=self.assets.get_metadata(record['source_asset_id'])['mime']
        original=prompts.store_source(raw,{'image/png':'.png','image/jpeg':'.jpg','image/webp':'.webp'}[mime],'source_image')
        reference=prompts.store_reference({'data':base64.b64encode(self.assets.read_bytes(record['preview_asset_id'])).decode()})['reference']
        snapshot=dict(run_id=record['id'],source='Multi Caption',type='IMAGE_PROMPT',
                      source_asset_id=record['source_asset_id'],character_id=record['character_id'],workflow_id=record['workflow_id'],
                      structured=record['normalized'],engines=[{k:r[k] for k in ('engine','status','raw_asset_id','error')} for r in record['engines']])
        saved=[]
        for variant in variants:
            item=prompts.save_prompt(dict(title=(body.get('title') or record['filename'])[:160]+' · '+variant,type='Image',model=variant,model_type=variant,
                                          prompt=record['outputs'][variant],negative_prompt=record['outputs']['negative'] if variant in ('pony','sdxl') else record['outputs']['avoid'],
                                          memo=record['notes'],tags=record['tags'],reference=reference,metadata=dict(snapshot,target_model=variant),
                                          assets=[dict(role='source_image',path=original['relative_path']),dict(role='reference_image',path=reference)]))
            self.repository.link(record['id'],item['id'],variant);saved.append(item['id'])
        return dict(saved=saved,session=self.repository.get(record['id']))
