"""Image Tools-owned adapter using existing model workers and common process/asset services."""
import json,re,sys,time
from pathlib import Path
from PIL import Image
from backend.services.tool_process import tools
from backend.services.assets import for_legacy

def run(context,body):
    import image_tools as images
    root=images.ROOT;dest=images.folder(context.id);dest.mkdir(parents=True,exist_ok=True)
    work=dest/'work';work.mkdir(exist_ok=True);model=body.get('_model');outputs=[];errors=[];began=time.perf_counter()
    assets=for_legacy(images.ASSET_DB,image_tools=images.DATA)
    def cpu_worker(request,name):
        path=work/(name+'.json');path.write_text(json.dumps(request),encoding='utf-8')
        return json.loads(tools.run([sys.executable,str(images.PROJECT/'webui/image_operation_worker.py'),str(path)])['stdout'])
    for index,ident in enumerate(body['ids'],1):
        context.check();inp=images.load(ident);source=images.folder(ident)/'input.png';start=time.perf_counter();op=body['operation'];stats={};target=None;mask=None
        with Image.open(source) as im:before=list(im.size)
        try:
            if op=='upscale':
                raw=work/f'upscale-{index}.png';native=model['native_scale'];scale=int(body.get('scale',4))
                command=[str(root/model['runtime']),'-i',str(source),'-o',str(raw),'-m',str(root/model['model_directory']),'-n',model['model_name'],'-s',str(native),'-t',str(model['tile']),'-g','0','-j','1:1:1']
                process=tools.run(command,cwd=str((root/model['runtime']).parent));stats={'gpu':True,'worker_pid':process['process']['pid'],'worker_exited':True,'backend':'ncnn-vulkan','native_scale':native,'output_scale':scale}
                source=raw;target=[before[0]*scale,before[1]*scale]
            elif op=='background':
                raw=work/f'background-{index}.png';mask=work/f'mask-{index}.png'
                process=tools.run([sys.executable,str(images.PROJECT/'webui/background_worker.py'),str(root/model['path']),str(source),str(raw),str(mask),model['backend']])
                stats=json.loads(process['stdout']);source=raw
            fmt='PNG' if op=='background' else body.get('format','PNG');ext={'PNG':'png','JPEG':'jpg','WEBP':'webp','AVIF':'avif'}[fmt]
            filename=re.sub(r'[^\w.\-]','_',f'{index:02d}-{Path(inp["name"]).stem[:60]}-{op}.{ext}')
            staged=work/filename;transformed=cpu_worker(dict(input=str(source),output=str(staged),body=body,format=fmt,target_size=target),f'encode-{index}')
            context.check();asset=assets.store_file(staged,'image_tools',relative_path=context.id+'/'+filename,source=context.id,role='image_output');context.output(asset,'image_output')
            out=dict(input=inp['name'],filename=filename,original_resolution=before,output_resolution=transformed['output_resolution'],format=fmt,seconds=time.perf_counter()-start,metrics=stats or transformed,asset_id=asset['id'],url='/api/images/file/'+context.id+'/'+filename)
            if mask:
                a=assets.store_file(mask,'image_tools',relative_path=context.id+'/'+mask.name,source=context.id,role='mask');context.output(a,'mask');out['mask_url']='/api/images/file/'+context.id+'/'+mask.name
            outputs.append(out)
        except (ValueError,RuntimeError,OSError) as exc:errors.append(dict(input_id=ident,error=str(exc)))
        context.progress(index/len(body['ids'])*95,f'{index} / {len(body["ids"])} images','processing')
        images.save(dict(id=context.id,status='running',operation=op,total=len(body['ids']),completed=index,outputs=outputs,errors=errors))
    context.check()
    files=[str(dest/o['filename']) for o in outputs]+[str(dest/o['mask_url'].rsplit('/',1)[-1]) for o in outputs if o.get('mask_url')]
    cpu_worker(dict(zip=True,files=files,output=str(work/'outputs.zip')),'zip')
    a=assets.store_file(work/'outputs.zip','image_tools',relative_path=context.id+'/outputs.zip',source=context.id,role='archive');context.output(a,'archive')
    result=dict(id=context.id,status='complete' if not errors else 'failed',operation=body['operation'],total=len(body['ids']),completed=len(body['ids']),outputs=outputs,errors=errors,seconds=time.perf_counter()-began,zip_url='/api/images/file/'+context.id+'/outputs.zip')
    if errors:result['error']='Some image operations failed'
    images.save(result);return result
