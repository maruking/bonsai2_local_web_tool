"""Pixel authority. All bounds use the EXIF-oriented image; right/bottom exclusive."""
import math

def number(v):
    if isinstance(v,bool):raise ValueError('Invalid coordinate')
    try:v=float(v)
    except (TypeError,ValueError):raise ValueError('Invalid coordinate') from None
    if not math.isfinite(v):raise ValueError('Coordinate must be finite')
    return v

def ratio(value):
    try:a,b=map(number,str(value).split(':'))
    except (ValueError,TypeError):raise ValueError('Use width:height ratio') from None
    if not (0<a<=10000 and 0<b<=10000 and .05<=a/b<=20):raise ValueError('Ratio outside supported range')
    return a/b

def bounds(value,width,height,minimum=16,lock=None):
    if not isinstance(value,dict):raise ValueError('Bounds must be an object')
    x,y,w,h=[number(value.get(k)) for k in ('x','y','width','height')]
    if w<=0 or h<=0 or min(width,height)<minimum:raise ValueError('Crop too small')
    pw=max(minimum,min(width,round(w*width)));ph=max(minimum,min(height,round(h*height)))
    if lock:
        r=ratio(lock);pw=min(pw,round(ph*r));ph=round(pw/r)
        if ph>height:ph=height;pw=round(ph*r)
        if pw<minimum or ph<minimum:raise ValueError('Crop too small for ratio')
    left=max(0,min(width-pw,round(x*width)));top=max(0,min(height-ph,round(y*height)))
    p=dict(left=left,top=top,right=left+pw,bottom=top+ph,width=pw,height=ph)
    n=dict(x=left/width,y=top/height,width=pw/width,height=ph/height)
    return p,n

def union(boxes):
    if not boxes:return None
    x=min(b[0] for b in boxes);y=min(b[1] for b in boxes)
    return [x,y,max(b[0]+b[2] for b in boxes)-x,max(b[1]+b[3] for b in boxes)-y]

def coverage(box,crop):
    if not box:return None
    x,y,w,h=box;a,b,c,d=crop
    return min(1,max(0,min(x+w,a+c)-max(x,a))*max(0,min(y+h,b+d)-max(y,b))/(w*h)) if w*h else 0

def fitted(width,height,target,center=(.5,.5),required=None,scale=1):
    r=ratio(target);w=min(width,height*r)*scale;h=w/r
    nw,nh=w/width,h/height
    x=max(0,min(1-nw,center[0]-nw/2));y=max(0,min(1-nh,center[1]-nh/2))
    if required:
        rx,ry,rw,rh=required
        if rw>nw+1e-9 or rh>nh+1e-9:return None
        x=max(max(0,rx+rw-nw),min(x,min(rx,1-nw)));y=max(max(0,ry+rh-nh),min(y,min(ry,1-nh)))
    return dict(x=x,y=y,width=nw,height=nh)
