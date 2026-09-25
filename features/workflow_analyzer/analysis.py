"""Deterministic groups, graph flow and conservative potential issues."""
from collections import Counter,defaultdict,deque
from .guidance import guidance

GROUPS={
 'MODEL LOAD':{'CheckpointLoaderSimple','UNETLoader','CLIPLoader','DualCLIPLoader','TripleCLIPLoader','VAELoader','LoraLoader','LoraLoaderModelOnly','UpscaleModelLoader'},
 'PROMPT / TEXT':{'CLIPTextEncode'}, 'CONDITIONING':{'ConditioningCombine','ConditioningConcat','ConditioningSetArea','ConditioningAverage','FluxGuidance'},
 'IMAGE INPUT':{'LoadImage','LoadImageMask'}, 'LATENT':{'EmptyLatentImage','EmptySD3LatentImage','LatentUpscale','LatentUpscaleBy'},
 'SAMPLING':{'KSampler','KSamplerAdvanced','KSamplerSelect','BasicScheduler','SamplerCustom','SamplerCustomAdvanced','BasicGuider','RandomNoise'},
 'VAE':{'VAEDecode','VAEEncode','VAEDecodeTiled','VAEEncodeTiled'},
 'CONTROL':{'ControlNetLoader','ControlNetApply','ControlNetApplyAdvanced'},
 'REFERENCE / IDENTITY':{'IPAdapter','IPAdapterAdvanced','IPAdapterUnifiedLoader'},
 'UPSCALE':{'ImageUpscaleWithModel','ImageScale','ImageScaleBy'},
 'POST PROCESS':{'ImageInvert','ImageBlend','ImageCompositeMasked'},
 'VIDEO':{'LoadVideo','WanImageToVideo','VHS_LoadVideo','VHS_VideoCombine'},
 'AUDIO':{'LoadAudio','SaveAudio'}, 'OUTPUT':{'SaveImage','PreviewImage','SaveVideo'},
 'UTILITY':{'Note','MarkdownNote','Reroute','PrimitiveNode'},
}
REQUIRED={'KSampler':('model','positive','negative','latent_image'),'VAEDecode':('samples','vae'),'VAEEncode':('pixels','vae'),'CLIPTextEncode':('clip',),'SaveImage':('images',),'ControlNetApplyAdvanced':('positive','negative','control_net','image')}

def build(source,availability):
 r=source['record'];parsed=source['parsed'];nodes=source['nodes'];edges=source['edges'];ids={n['id']:n for n in nodes}
 issues=[];groups=defaultdict(list);parameters=[];incoming=defaultdict(list);outgoing=defaultdict(list)
 def issue(code,text,targets):issues.append(dict(code=code,severity='POTENTIAL ISSUE',message=text,node_ids=targets))
 if source.get('unexpanded_subgraphs'):issue('unexpanded_subgraph','内包Subgraphは未展開。内部のParameter・接続はこの解析の対象外。',[])
 if len(ids)!=len(nodes):issue('duplicate_id','同一Node IDが複数存在する。接続解釈を確認。',[])
 for n in nodes:
  n['group']=next((g for g,types in GROUPS.items() if n['type'] in types),'UNKNOWN');groups[n['group']].append(n['id'])
  for key,value in ({} if n['type'] in ('Note','MarkdownNote') else n['parameters']).items():
   impact,guide=guidance(key)
   parameters.append(dict(id=n['id']+':'+key,node_id=n['id'],node_type=n['type'],name=key,current=value,impact=impact,general_guidance=guide,context='Node #'+n['id']+' / '+n['group'],semantic_confidence='UNKNOWN' if key.startswith('widget_') else 'EXTRACTED'))
  if n['type'] in ('KSampler','KSamplerAdvanced'):
   for key in ('steps','cfg','denoise'):
    if key not in n['parameters']:parameters.append(dict(id=n['id']+':'+key,node_id=n['id'],node_type=n['type'],name=key,current=None,impact=guidance(key)[0],general_guidance=guidance(key)[1],context='未取得または非対応Parameter',semantic_confidence='UNKNOWN'))
 for e in edges:
  incoming[e['target']].append(e);outgoing[e['source']].append(e)
  if e['source'] not in ids or e['target'] not in ids:issue('dangling','接続先または接続元Nodeが存在しない。',[e['source'],e['target']]);continue
  target=ids[e['target']];slot=e.get('target_slot');ports=target['inputs']
  if isinstance(slot,int) and 0<=slot<len(ports) and isinstance(ports[slot],dict):
   port=ports[slot];e['target_input']=port.get('name');expected=port.get('type');actual=e.get('type')
   if isinstance(expected,str) and isinstance(actual,str) and expected not in ('*',actual) and actual!='*' and ',' not in expected:issue('type_flow',f'接続型 {actual} → {expected}。Custom Nodeの特殊型か確認。',[e['source'],e['target']])
 for n in nodes:
  if n.get('mode') in (2,4):continue
  bound={e.get('target_input') for e in incoming[n['id']]}
  missing=[key for key in REQUIRED.get(n['type'],()) if key not in bound and key not in n['parameters']]
  if missing:issue('required_input','既知Nodeの入力が未接続: '+', '.join(missing),[n['id']])
  if not incoming[n['id']] and not outgoing[n['id']] and n['group']!='UTILITY':issue('isolated','孤立Node。意図的に未使用か確認。',[n['id']])
  elif not outgoing[n['id']] and n['group'] not in ('OUTPUT','UTILITY','VIDEO','AUDIO'):issue('unused_output','出力接続がない。未使用または副作用Nodeか確認。',[n['id']])
  p=n['parameters'];w=p.get('width');h=p.get('height')
  if isinstance(w,(int,float)) and isinstance(h,(int,float)) and w*h>4096*4096:issue('resolution','4096²を超えるpixel数。処理負荷を確認。',[n['id']])
  for key,limit in [('batch_size',8),('batch',8),('frame_count',128),('frames',128)]:
   if isinstance(p.get(key),(int,float)) and p[key]>limit:issue('large_'+key,f'{key}が{limit}を超える。メモリと処理時間を確認。',[n['id']])
  if n['group']=='UPSCALE' and any(ids.get(e['source'],{}).get('group')=='UPSCALE' for e in incoming[n['id']]):issue('resize_chain','連続resize/upscale。画質と処理負荷を確認。',[n['id']])
  if n['type'] in ('ConditioningCombine','ConditioningConcat'):issue('conditioning','複数条件の合成。矛盾する指示がないか確認。',[n['id']])
 loaders=[n for n in nodes if n['type'] in ('CheckpointLoaderSimple','UNETLoader')]
 if len(loaders)>1:issue('multiple_models','複数の主要model loader。実際に同時使用するか確認。',[n['id'] for n in loaders])
 signatures=defaultdict(list)
 for n in loaders:signatures[(n['type'],str(n['parameters']))].append(n['id'])
 for same in signatures.values():
  if len(same)>1:issue('duplicate_loader','同じ設定のmodel loaderが複数。意図的な分岐か確認。',same)
 vaes=[n['id'] for n in nodes if n['type']=='VAELoader']
 if len(vaes)>1:issue('multiple_vae','複数VAE。encode/decodeで意図した組合せか確認。',vaes)
 for m in availability:
  if m['status']=='MISSING':issue('missing_model','Registry cacheにModel参照が見つからない: '+m['name'],[])
 # Node-level topological layers, not a fabricated linear chain for a branched graph.
 degree={k:0 for k in ids};adj=defaultdict(list)
 for e in edges:
  if e['source'] in ids and e['target'] in ids:degree[e['target']]+=1;adj[e['source']].append(e['target'])
 ready=deque(k for k,d in degree.items() if not d);flow=[];seen=set()
 while ready:
  layer=list(ready);ready.clear();seen.update(layer)
  flow.append([dict(id=k,type=ids[k]['type'],group=ids[k]['group']) for k in layer])
  for k in layer:
   for target in adj[k]:
    degree[target]-=1
    if degree[target]==0:ready.append(target)
 if len(seen)<len(ids):issue('cycle','循環または循環に依存するNode。特殊接続を確認。',[k for k in ids if k not in seen])
 custom=Counter(n['node_type'] for n in parsed['nodes'] if n['kind']!='built_in' or ids.get(n['node_id'],{}).get('group')=='UNKNOWN')
 costs=[]
 if loaders:costs.append('Modelの規模・精度がVRAMへ影響。file sizeはVRAM必要量ではない。')
 if len(loaders)>1:costs.append('複数model loader。同時常駐するか確認。')
 for n in nodes:
  p=n['parameters']
  if n['group']=='UPSCALE':costs.append('Upscale #'+n['id']+' は後段pixel数・処理量に影響。')
  if any(k in p for k in ('width','height','batch_size','frames','frame_count','length')):costs.append('Node #'+n['id']+' の解像度・batch・frame設定を確認。')
 experiments=[]
 for p in parameters:
  value=p['current'];suggested=None
  if isinstance(value,(int,float)) and not isinstance(value,bool):
   if p['name']=='steps' and value>2:suggested=max(1,int(value*.8))
   if p['name']=='denoise' and 0<value<=1:suggested=round(max(0,value-.1),3)
  if suggested is not None:experiments.append(dict(parameter_id=p['id'],node_id=p['node_id'],parameter=p['name'],current=value,suggested=suggested,reason='General guidance: '+p['general_guidance']+' 他の条件とseedを固定して1項目だけ比較。'))
 return dict(schema_version=1,workflow_id=r['id'],name=r['name'],type=parsed['type'],library_type=r['workflow_type'],category=r['category'],path=r['relative_path'],workflow_hash=source['sha256'],indexed_hash=r['sha256'],node_count=len(nodes),link_count=len(edges),node_groups=dict(groups),nodes=nodes,connections=edges,flow=flow,parameters=parameters,model_references=parsed['models'],loras=[m for m in parsed['models'] if m['type']=='LoRA'],vae=[m for m in parsed['models'] if m['type']=='VAE'],text_encoders=[m for m in parsed['models'] if m['type']=='Text Encoder'],custom_nodes=[dict(type=t,count=c,known='KNOWN ROLE' if any(t in types for types in GROUPS.values()) else 'UNKNOWN',installed='UNKNOWN') for t,c in custom.items()],input_nodes=[n['id'] for n in nodes if n['group']=='IMAGE INPUT'],output_nodes=[n['id'] for n in nodes if n['group']=='OUTPUT'],save_nodes=[n['id'] for n in nodes if n['type'].startswith('Save') or n['type']=='VHS_VideoCombine'],note_nodes=parsed['notes'],unknown_nodes=groups.get('UNKNOWN',[]),model_availability=availability,issues=issues,cost_hints=costs,user_knowledge={k:r[k] for k in ('usage_summary','notes','warnings','known_issues')},experiments=experiments)
