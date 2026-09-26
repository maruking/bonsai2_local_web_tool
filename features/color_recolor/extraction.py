"""Bounded deterministic sampling. Hidden RGB of transparent pixels is excluded."""
import math
import numpy as np
from PIL import Image
from .colors import color

def region(scope,value,size,source=None):
    w,h=size
    if value is None:value=dict(x=0,y=0,width=1,height=1)
    values=[value.get(k) for k in ('x','y','width','height')]
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in values):raise ValueError('Invalid region coordinates')
    x,y,rw,rh=values
    if x<0 or y<0 or rw<=0 or rh<=0 or x+rw>1.000001 or y+rh>1.000001:raise ValueError('Region must be within image')
    l,t=max(0,round(x*w)),max(0,round(y*h));r,b=min(w,round((x+rw)*w)),min(h,round((y+rh)*h))
    if r<=l or b<=t:raise ValueError('Region is smaller than one pixel')
    return dict(scope=scope,source=source or 'WHOLE_IMAGE',pixel_bounds=dict(left=l,top=t,right=r,bottom=b,width=r-l,height=b-t),normalized_bounds=dict(x=l/w,y=t/h,width=(r-l)/w,height=(b-t)/h))

def extract(image,reg,settings,threshold=None):
    threshold=settings['alpha_threshold'] if threshold is None else threshold
    if type(threshold) is not int or not 1<=threshold<=255:raise ValueError('Alpha threshold must be 1–255')
    p=reg['pixel_bounds'];im=image.crop((p['left'],p['top'],p['right'],p['bottom'])).convert('RGBA');im.thumbnail((settings['sample_dimension'],settings['sample_dimension']),Image.Resampling.NEAREST)
    a=np.asarray(im);valid=a[:,:,3]>=threshold;pixels=a[:,:,:3][valid]
    if not len(pixels):raise ValueError('No visible pixels above alpha threshold in selected region')
    quant=Image.fromarray(pixels.reshape(1,-1,3)).quantize(colors=settings['max_colors'],method=Image.Quantize.MEDIANCUT,dither=Image.Dither.NONE)
    labels=np.asarray(quant).reshape(-1);counts=np.bincount(labels,minlength=settings['max_colors']);palette=quant.getpalette()
    border=np.zeros(valid.shape,dtype=bool);border[0,:]=True;border[-1,:]=True;border[:,0]=True;border[:,-1]=True
    border_labels=labels[border[valid]];bc=np.bincount(border_labels,minlength=settings['max_colors']);entries=[];rank=0
    for i in sorted(range(len(counts)),key=lambda i:(-int(counts[i]),i)):
        if not counts[i]:continue
        frac=int(counts[i])/len(pixels);background=bool(len(border_labels) and bc[i]/len(border_labels)>=settings['background_border_ratio'] and frac>=settings['background_pixel_ratio'])
        role='BACKGROUND' if background else ['PRIMARY','SECONDARY','ACCENT'][min(rank,2)]
        if not background:rank+=1
        entries.append(dict(color(palette[i*3:i*3+3]),palette_id='color-'+str(i),role=role,background_candidate=background,pixel_ratio=round(frac,8),sample_count=int(counts[i]),region=reg,source='CPU_QUANTIZATION',notes=''))
    return dict(palette=entries,sampling=dict(size=list(im.size),valid_samples=len(pixels),excluded_samples=int(valid.size-len(pixels)),alpha_threshold=threshold,method='NEAREST / MEDIANCUT',color_space='sRGB D65; embedded ICC profiles not transformed'))
