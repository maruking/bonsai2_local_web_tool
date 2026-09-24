"""Deterministic ComfyUI UI/API workflow extraction; never evaluates node content."""
import json,re
from pathlib import PurePath

MODEL_KEYS={'ckpt_name':'Checkpoint','checkpoint':'Checkpoint','unet_name':'Diffusion Model','model_name':'Diffusion Model','lora_name':'LoRA','vae_name':'VAE','clip_name':'Text Encoder','text_encoder':'Text Encoder','control_net_name':'ControlNet','controlnet_name':'ControlNet','upscale_model':'Upscaler'}
MODEL_EXT=('.safetensors','.ckpt','.pt','.pth','.gguf','.onnx','.bin')
CORE_TYPES={'CheckpointLoaderSimple','UNETLoader','CLIPLoader','VAELoader','LoraLoader','LoraLoaderModelOnly','ControlNetLoader','KSampler','KSamplerAdvanced','KSamplerSelect','BasicScheduler','CLIPTextEncode','VAEDecode','VAEEncode','SaveImage','SaveVideo','LoadImage','LoadImageMask','PreviewImage','EmptyLatentImage','UpscaleModelLoader','ImageUpscaleWithModel','ImageScale','ImageScaleBy','LoadVideo','Note','MarkdownNote'}

def normal_name(raw):return raw.replace('\\','/').split('/')[-1].casefold()
def classify_model(key,node_type):
 key=key.lower();typ=node_type.lower()
 if key=='lora':return 'LoRA'
 if key=='model_name' or key.startswith('widget_'):
  for word,category in [('upscale','Upscaler'),('lora','LoRA'),('vae','VAE'),('clip','Text Encoder'),('textencod','Text Encoder'),('checkpoint','Checkpoint'),('ckpt','Checkpoint'),('unet','Diffusion Model'),('diffusion','Diffusion Model'),('control','ControlNet')]:
   if word in typ:return category
 if key in MODEL_KEYS:return MODEL_KEYS[key]
 if not key.endswith(('_name','_model','_filename')):return None
 for word,category in [('lora','LoRA'),('checkpoint','Checkpoint'),('ckpt','Checkpoint'),('unet','Diffusion Model'),('diffusion','Diffusion Model'),('vae','VAE'),('control','ControlNet'),('upscale','Upscaler'),('clip','Text Encoder'),('text_encoder','Text Encoder')]:
  if word in key or word in typ:return category
 return 'Other'
def model_value(value):return isinstance(value,str) and value.lower().endswith(MODEL_EXT) and len(value)<500
def field(values,keys):
 for key in keys:
  if key in values and isinstance(values[key],(str,int,float)) and not isinstance(values[key],bool):return values[key]
 return None

def parse(raw,filename):
 try:data=json.loads(raw.decode('utf-8-sig'))
 except (UnicodeDecodeError,json.JSONDecodeError) as exc:raise ValueError('Invalid JSON: '+str(exc)[:150]) from exc
 if not isinstance(data,dict):return None
 if isinstance(data.get('nodes'),list):
  fmt='ui';nodes=data['nodes'];links=data.get('links') or [];version=data.get('version');title=data.get('title') or filename.rsplit('.',1)[0]
 elif data and all(isinstance(v,dict) and isinstance(v.get('class_type'),str) for v in data.values()):
  fmt='api';nodes=[dict(id=k,type=v['class_type'],inputs=v.get('inputs',{}),_meta=v.get('_meta',{})) for k,v in data.items()];links=[];version=None;title=filename.rsplit('.',1)[0]
 else:return None  # Valid sidecar JSON in workflow tree, not a ComfyUI workflow.
 if len(nodes)>20000:raise ValueError('Workflow node limit exceeded')
 link_sources={}
 if fmt=='ui' and isinstance(links,list):
  for link in links:
   if isinstance(link,list) and len(link)>=5:link_sources[str(link[0])]=str(link[1])+':'+str(link[2])
 out=[];models=[];notes=[];types=set();custom=set();values_all={};seen_models=set();connection_count=0
 for node in nodes:
  if not isinstance(node,dict):raise ValueError('Invalid node record')
  typ=str(node.get('type') or node.get('class_type') or 'Unknown');ident=str(node.get('id',''));types.add(typ)
  props=node.get('properties') or {};cnr=str(props.get('cnr_id') or '') if isinstance(props,dict) else ''
  kind='built_in' if cnr=='comfy-core' or typ in CORE_TYPES else 'custom_or_unknown'
  if kind!='built_in':custom.add(typ)
  inputs=node.get('inputs') or {};widgets=node.get('widgets_values') or []
  vals={};connections=[]
  if isinstance(inputs,dict):
   for key,value in inputs.items():
    if isinstance(value,list) and len(value)>=2:connections.append(str(value[0])+':'+str(value[1]))
    elif isinstance(value,(str,int,float,bool)):vals[key]=value
  elif isinstance(inputs,list):
   widget_items=[i for i in inputs if isinstance(i,dict) and i.get('widget')]
   if isinstance(widgets,list):
    for i,item in enumerate(widget_items):
     if i<len(widgets):vals[str(item.get('name','widget'+str(i)))]=widgets[i]
   for item in inputs:
    if isinstance(item,dict) and item.get('link') is not None:
     source=link_sources.get(str(item['link']))
     connections.append((source+' → ' if source else 'link ')+ident+':'+str(item.get('name') or '?'))
  if fmt=='ui' and isinstance(widgets,list):
   # Some custom nodes omit widget metadata. Only filename-shaped values are labelled Other.
   for value in widgets:
    if model_value(value) and value not in vals.values():vals['widget_model_'+str(len(vals))]=value
    if isinstance(value,dict):
     for key,entry in value.items():
      if model_value(entry):vals['widget_'+str(key)+'_'+str(len(vals))]=entry
  connection_count+=len(connections)
  for key,value in vals.items():
   category=classify_model(key,typ)
   if category and model_value(value):
    identity=(category,value,ident)
    if identity not in seen_models:models.append(dict(type=category,raw_filename=value,normalized_filename=normal_name(value),source_node_id=ident,source_node_type=typ));seen_models.add(identity)
   if key.lower() in ('steps','cfg','denoise','width','height','sampler_name','scheduler','image') and key.lower() not in values_all:values_all[key.lower()]=value
  if any(word in typ.casefold() for word in ('note','markdown')):
   content=next((v for v in vals.values() if isinstance(v,str) and len(v)>3),None)
   if content is None and isinstance(widgets,list):content=next((v for v in widgets if isinstance(v,str) and len(v)>3),None)
   if content:notes.append(dict(node_id=ident,text=content[:12000]))
  out.append(dict(node_id=ident,node_type=typ,kind=kind,title=str(node.get('title') or (node.get('_meta') or {}).get('title') or '')[:200],connections=connections[:200]))
 link_count=len(links) if fmt=='ui' and isinstance(links,(list,dict)) else connection_count
 image=any('loadimage' in t.casefold() for t in types)
 if any('savevideo' in t.casefold() or 'videocombine' in t.casefold() or 'imgtovideo' in t.casefold() for t in types):workflow_type='VIDEO'
 elif any('face' in t.casefold() for t in types):workflow_type='FACE'
 elif any('upscale' in t.casefold() for t in types):workflow_type='UPSCALE'
 elif image:workflow_type='EDIT'
 elif any('saveimage' in t.casefold() for t in types):workflow_type='IMAGE'
 else:workflow_type='OTHER'
 return dict(name=str(title)[:250],format=fmt,format_version=str(version)[:50] if version is not None else None,node_count=len(out),link_count=link_count,node_types=sorted(types),custom_types=sorted(custom),models=models,nodes=out,notes=notes,settings=values_all,type=workflow_type,input_image=image,output_nodes=[x for x in out if 'save' in x['node_type'].casefold() or 'preview' in x['node_type'].casefold()])
