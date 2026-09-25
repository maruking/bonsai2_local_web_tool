"""Extended, read-only graph contract. Positional widgets require an exact known schema."""
import json
from .parser import parse

WIDGETS = {
 'KSampler': ('seed','control_after_generate','steps','cfg','sampler_name','scheduler','denoise'),
 'KSamplerAdvanced': ('add_noise','noise_seed','control_after_generate','steps','cfg','sampler_name','scheduler','start_at_step','end_at_step','return_with_leftover_noise'),
 'EmptyLatentImage': ('width','height','batch_size'),
 'CheckpointLoaderSimple': ('ckpt_name',), 'UNETLoader': ('unet_name','weight_dtype'),
 'VAELoader': ('vae_name',), 'CLIPLoader': ('clip_name','type','device'),
 'LoraLoader': ('lora_name','strength_model','strength_clip'),
 'LoraLoaderModelOnly': ('lora_name','strength_model'),
 'CLIPTextEncode': ('text',), 'SaveImage': ('filename_prefix',),
 'ImageScale': ('upscale_method','width','height','crop'),
 'ImageScaleBy': ('upscale_method','scale_by'),
 'ControlNetApplyAdvanced': ('strength','start_percent','end_percent'),
 'BasicScheduler': ('scheduler','steps','denoise'),
}

def structure(raw, filename):
 parsed=parse(raw,filename)
 if parsed is None:raise ValueError('Not a ComfyUI workflow')
 data=json.loads(raw.decode('utf-8-sig'));ui=parsed['format']=='ui'
 original=data['nodes'] if ui else [dict(id=k,type=v['class_type'],inputs=v.get('inputs',{})) for k,v in data.items()]
 if len(original)>3000:raise ValueError('Analyzer limit is 3000 nodes; Library record is preserved')
 nodes=[];edges=[]
 for n in original:
  ident=str(n.get('id',''));typ=str(n.get('type','Unknown'));values={};inputs=n.get('inputs',[] if ui else {}) or ([] if ui else {});widgets=n.get('widgets_values') or []
  if isinstance(inputs,dict):
   for key,value in inputs.items():
    if isinstance(value,list) and len(value)==2 and isinstance(value[1],int):edges.append(dict(source=str(value[0]),source_slot=value[1],target=ident,target_input=key,type=None))
    elif isinstance(value,(str,int,float,bool)) or value is None:values[key]=value
  elif isinstance(inputs,list) and isinstance(widgets,list):
   # Exact stock schemas include frontend-only seed controls. Unknown positions remain anonymous.
   schema=WIDGETS.get(typ)
   if schema and len(widgets)==len(schema):
    for i,key in enumerate(schema):
     if i<len(widgets) and (isinstance(widgets[i],(str,int,float,bool)) or widgets[i] is None):values[key]=widgets[i]
   else:
    for i,value in enumerate(widgets):
     if isinstance(value,(str,int,float,bool)) or value is None:values['widget_'+str(i)]=value
  if isinstance(widgets,dict):
   values.update({k:v for k,v in widgets.items() if isinstance(v,(str,int,float,bool)) or v is None})
  nodes.append(dict(id=ident,type=typ,parameters=values,inputs=inputs if isinstance(inputs,list) else [],outputs=n.get('outputs') or [],mode=n.get('mode',0)))
 if ui:
  for link in data.get('links') or []:
   if isinstance(link,list) and len(link)>=6:edges.append(dict(id=str(link[0]),source=str(link[1]),source_slot=link[2],target=str(link[3]),target_slot=link[4],type=link[5]))
   elif isinstance(link,dict):edges.append(dict(id=str(link.get('id')),source=str(link.get('origin_id')),source_slot=link.get('origin_slot'),target=str(link.get('target_id')),target_slot=link.get('target_slot'),type=link.get('type')))
 if len(edges)>20000:raise ValueError('Analyzer edge limit exceeded')
 definitions=data.get('definitions') or {}
 subgraphs=definitions.get('subgraphs',[]) if isinstance(definitions,dict) else []
 return dict(parsed=parsed,nodes=nodes,edges=edges,unexpanded_subgraphs=len(subgraphs))
