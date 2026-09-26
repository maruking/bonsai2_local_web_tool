import uuid
from .geometry import bounds,coverage,union,fitted,ratio

INTENTS=['PROFILE IMAGE','PORTRAIT','FULL BODY','SOCIAL 1:1','VERTICAL 9:16','LANDSCAPE 16:9','THUMBNAIL','CUSTOM']

def describe(value,metrics,context,target,resolution,kind='USER_ADJUSTED',lock=False):
    w,h=metrics['width'],metrics['height'];p,n=bounds(value,w,h,lock=target if lock else None);crop=[n[k] for k in ('x','y','width','height')]
    subject=metrics['subject_region'];face=union([f['bbox'] for f in metrics['faces']]);coverage_faces=[coverage(f['bbox'],crop) for f in metrics['faces']]
    risk=[]
    def warn(code,severity,message):risk.append(dict(code=code,severity=severity,message=message))
    face_coverage=min(coverage_faces) if coverage_faces else None;subject_coverage=coverage(subject,crop)
    margins={k:None for k in ('margin_left','margin_right','margin_top','margin_bottom')}
    if subject:
        x,y,sw,sh=subject;cx,cy,cw,ch=crop
        margins=dict(margin_left=(x-cx)/cw,margin_right=(cx+cw-x-sw)/cw,margin_top=(y-cy)/ch,margin_bottom=(cy+ch-y-sh)/ch)
    headroom=(face[1]-crop[1])/crop[3] if face else None
    if face_coverage is not None and face_coverage<.999:warn('FACE_CUT','HIGH','Face candidate crosses crop boundary; expand or shift the crop.')
    if len(coverage_faces)>1 and face_coverage<.999:warn('MULTI_SUBJECT_RISK','HIGH','Not all detected faces fit. Consider a wider ratio.')
    if headroom is not None and headroom<.04:warn('HEADROOM_LOW','MEDIUM','Little space above face candidates. Add top margin.')
    if headroom is not None and headroom>.3:warn('HEADROOM_HIGH','LOW','Potential excess headroom; intentional empty space may be appropriate.')
    if subject:
        if min(margins['margin_left'],margins['margin_right'])<.03:warn('SIDE_MARGIN_LOW','LOW','Subject proxy is near a side edge; inspect manually.')
        if margins['margin_bottom']<.03:warn('BOTTOM_MARGIN_LOW','LOW','Subject proxy approaches the bottom edge.')
        fraction=subject[2]*subject[3]/(crop[2]*crop[3])
        if fraction<.15:warn('SUBJECT_TOO_SMALL','INFO','Subject proxy occupies little crop area; consider a tighter crop.')
        if fraction>.9:warn('SUBJECT_TOO_LARGE','LOW','Subject proxy fills most of the crop; check margins.')
    framing=context.get('framing','')
    body_cut=(subject_coverage is not None and subject_coverage<.999) if metrics['subject_basis']=='ALPHA_FOREGROUND' else (crop[1]>0 or crop[1]+crop[3]<.999)
    if framing in ('FULL_BODY','COWBOY') and body_cut:
        warn('BODY_CUT','MEDIUM','Full-body/cowboy context: inspect head, knees and feet. Metadata is not a measured body boundary.')
    clothing=context.get('clothing') or {}
    for item in clothing.get('items',[]):
        lower='legs' in item.get('body_regions',[]) or item.get('category') in ('DRESS','BOTTOM','LEGWEAR','FOOTWEAR')
        side=item.get('category') in ('CAPE','OUTERWEAR')
        if (lower and crop[1]+crop[3]<.999) or (side and (crop[0]>0 or crop[0]+crop[2]<.999)):
            warn('IMPORTANT_CLOTHING_CUT','MEDIUM','Potential cut of '+(item.get('name') or item['category'])+'; clothing metadata has no pixel mask.')
    tw,th=resolution
    if type(tw) is not int or type(th) is not int or not 1<=tw<=16384 or not 1<=th<=16384 or tw*th>64000000:raise ValueError('Invalid target resolution')
    scale=max(tw/p['width'],th/p['height'])
    if scale>1:warn('UPSCALE_REQUIRED','HIGH' if scale>=2 else 'INFO',('Large upscale required' if scale>=2 else 'Upscale required')+f' ({scale:.2f}x); planning only, no resize/upscale execution.')
    if abs(tw/th-p['width']/p['height'])>.01:warn('UNKNOWN','LOW','Target resolution ratio differs from crop; Image Tools will preserve native crop pixels.')
    if not subject and not face:warn('UNKNOWN','INFO','No spatial subject evidence; centered crop is a geometric proposal only.')
    return dict(crop_id=uuid.uuid4().hex,kind=kind,target_ratio=target,pixel_bounds=p,normalized_bounds=n,subject_coverage=subject_coverage,face_coverage=face_coverage,headroom=headroom,**margins,risk_flags=risk,reason={'CENTERED':'Largest centered crop at the requested ratio.','FACE_SAFE':'All measured face candidates plus top margin fit inside this crop.','FULL_BODY_SAFE':'Full-body metadata and alpha foreground bounds fit; verify image content.','SUBJECT_FOCUSED':'Crop shifted toward the measured content proxy.'}.get(kind,'User adjusted; CPU bounds validation applied.'),source='USER_DEFINED' if kind=='USER_ADJUSTED' else 'CPU_DETERMINISTIC',target_resolution=[tw,th],upscale_factor=scale)

def generate(metrics,context,target,resolution,intent):
    ratio(target)
    if intent not in INTENTS:raise ValueError('Unknown crop intent')
    w,h=metrics['width'],metrics['height'];out=[]
    def add(kind,value):
        if value is None:return
        candidate=describe(value,metrics,context,target,resolution,kind,True)
        if kind=='FACE_SAFE' and (candidate['face_coverage']<.999 or (candidate['headroom'] or 0)<.039):return
        if kind=='FULL_BODY_SAFE' and candidate['subject_coverage']<.999:return
        out.append(candidate)
    add('CENTERED',fitted(w,h,target))
    face=union([f['bbox'] for f in metrics['faces']])
    if face:
        x,y,fw,fh=face;top=max(0,y-.05);required=[x,top,fw,y+fh-top]
        add('FACE_SAFE',fitted(w,h,target,(x+fw/2,y+fh/2),required))
    subject=metrics['subject_region']
    if context.get('framing')=='FULL_BODY' and subject and metrics['subject_basis']=='ALPHA_FOREGROUND':
        x,y,sw,sh=subject;pad=.02;required=[max(0,x-pad),max(0,y-pad),min(1,x+sw+pad)-max(0,x-pad),min(1,y+sh+pad)-max(0,y-pad)]
        add('FULL_BODY_SAFE',fitted(w,h,target,(x+sw/2,y+sh/2),required))
    if subject:add('SUBJECT_FOCUSED',fitted(w,h,target,metrics['center_of_interest'],scale=.8 if subject[2]*subject[3]<.3 else 1))
    preferred='FULL_BODY_SAFE' if intent=='FULL BODY' or context.get('framing')=='FULL_BODY' else 'FACE_SAFE' if intent in ('PROFILE IMAGE','PORTRAIT','THUMBNAIL') or context.get('framing') in ('FACE','HEAD_SHOULDERS') else 'CENTERED'
    return sorted(out,key=lambda c:(c['kind']!=preferred,sum(r['severity']=='HIGH' for r in c['risk_flags'])))[:4]
