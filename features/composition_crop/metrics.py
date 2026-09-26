"""Low-resolution alpha/edge proxies; no semantic segmentation or quality score."""
import numpy as np
from .geometry import union

def box(mask):
    ys,xs=np.nonzero(mask)
    if not len(xs):return None
    h,w=mask.shape
    return [float(xs.min()/w),float(ys.min()/h),float((xs.max()+1-xs.min())/w),float((ys.max()+1-ys.min())/h)]

def enrich(image,qa,dimension=512):
    im=image.copy();im.thumbnail((dimension,dimension));a=np.asarray(im,dtype=np.float32);alpha=a[:,:,3]/255
    rgb=a[:,:,:3]*alpha[:,:,None]+255*(1-alpha[:,:,None]);gray=rgb.mean(axis=2)
    edge=np.zeros(gray.shape,dtype=bool);edge[1:,1:]=(abs(gray[1:,1:]-gray[:-1,1:])+abs(gray[1:,1:]-gray[1:,:-1]))>30
    has_alpha=bool(np.any(alpha<.99) and np.any(alpha>.05));foreground=alpha>.05 if has_alpha else edge
    subject=box(foreground);basis='ALPHA_FOREGROUND' if has_alpha else 'EDGE_EXTENT_PROXY' if subject else 'UNKNOWN'
    faces=[]
    for f in qa.get('faces',[]):
        b=f.get('normalized_bbox')
        if not b or len(b)!=4 or not all(np.isfinite(v) for v in b) or b[2]<=0 or b[3]<=0:continue
        x,y,w,h=map(float,b);x=max(0,x);y=max(0,y);w=min(w,1-x);h=min(h,1-y)
        if w<=0 or h<=0:continue
        faces.append(dict(bbox=[x,y,w,h],pixel_bbox=[round(x*image.width),round(y*image.height),round(w*image.width),round(h*image.height)],center=[x+w/2,y+h/2],area_ratio=w*h,source=f.get('source','OPENCV_HAAR')))
    face=union([f['bbox'] for f in faces]);focal=face or subject
    center=[focal[0]+focal[2]/2,focal[1]+focal[3]/2] if focal else [.5,.5]
    cells=[];gh,gw=edge.shape
    for row in range(3):
        for col in range(3):
            region=edge[row*gh//3:(row+1)*gh//3,col*gw//3:(col+1)*gw//3]
            if region.size:cells.append(dict(x=col/3,y=row/3,width=1/3,height=1/3,edge_density=float(region.mean())))
    empty=min(cells,key=lambda c:c['edge_density']) if cells else None
    return dict(width=image.width,height=image.height,aspect_ratio=image.width/image.height,faces=faces,face_count=len(faces),face_detection=qa.get('face_detection','UNKNOWN'),face_error=qa.get('face_error'),subject_region=subject,subject_basis=basis,foreground_occupancy=float(foreground.mean()) if has_alpha else None,edge_density=float(edge.mean()),empty_space_estimate=float(1-edge.mean()),major_empty_space=empty,center_of_interest=center,center_source='FACE_CANDIDATES' if face else basis,subject_center_deviation=[subject[0]+subject[2]/2-.5,subject[1]+subject[3]/2-.5] if subject else None,face_center_deviation=[face[0]+face[2]/2-.5,face[1]+face[3]/2-.5] if face else None,face_size_ratio=sum(f['area_ratio'] for f in faces),headroom=face[1] if face else None,margin_left=subject[0] if subject else None,margin_right=1-subject[0]-subject[2] if subject else None,margin_top=subject[1] if subject else None,margin_bottom=1-subject[1]-subject[3] if subject else None,safe_crop_bounds=union(([subject] if subject else [])+[f['bbox'] for f in faces]),metric_method='EXIF oriented; alpha occupancy when available; <=512px edge extent is a content proxy, not a person mask. Empty space means low edge activity, not semantic emptiness.',qa_metrics=qa)
