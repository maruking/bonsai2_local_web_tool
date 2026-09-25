"""CPU proxies with explicit scale and coverage, not a universal aesthetic score."""
import io
import numpy as np
from PIL import Image
from backend.services.uploads import decode_image

def measure(raw,policy,dimension=512):
 im,meta=decode_image(raw,policy);width,height=im.size
 with Image.open(io.BytesIO(raw)) as original:alpha_present='A' in original.getbands() or 'transparency' in original.info
 im.thumbnail((dimension,dimension));rgba=np.asarray(im,dtype=np.float32);alpha=rgba[:,:,3]/255
 rgb=rgba[:,:,:3]*alpha[:,:,None]+255*(1-alpha[:,:,None]);gray=rgb[:,:,0]*.2126+rgb[:,:,1]*.7152+rgb[:,:,2]*.0722
 visible=alpha>.95;values=gray[visible];lap=None;edge=None
 if min(gray.shape)>=3:
  c=gray[1:-1,1:-1];valid=visible[1:-1,1:-1]&visible[:-2,1:-1]&visible[2:,1:-1]&visible[1:-1,:-2]&visible[1:-1,2:]
  v=(gray[:-2,1:-1]+gray[2:,1:-1]+gray[1:-1,:-2]+gray[1:-1,2:]-4*c)[valid]
  if v.size:lap=float(np.var(v));edge=float(np.mean((np.abs(gray[2:,1:-1]-gray[:-2,1:-1])+np.abs(gray[1:-1,2:]-gray[1:-1,:-2]))[valid]>40))
 border=np.concatenate([alpha[0,:],alpha[-1,:],alpha[:,0],alpha[:,-1]])
 return dict(width=width,height=height,aspect_ratio=round(width/height,5),file_size=len(raw),format=meta['format'],alpha_presence=alpha_present,transparent_fraction=float(np.mean(alpha<.01)),partial_alpha_fraction=float(np.mean((alpha>.01)&(alpha<.99))),border_transparency=float(np.mean(border<.99)),metric_size=list(im.size),brightness=float(values.mean()) if values.size else None,contrast=float(values.std()) if values.size else None,clipped_highlights=float(np.mean(values>=253)) if values.size else None,crushed_shadows=float(np.mean(values<=2)) if values.size else None,blur_score=lap,edge_density=edge,face_count=None,faces=[],face_detection='NOT_CONFIGURED',identity_similarity=None,identity_backend='NOT_CONFIGURED',text_detection='NOT_CONFIGURED',hand_detection='NOT_CONFIGURED',compression_artifact='NOT_ASSESSED',over_sharpen='NOT_ASSESSED',subject_location='UNKNOWN',metric_method='EXIF oriented; <=512px thumbnail; visible alpha >.95; luma 0..255; Laplacian variance; edge |dx|+|dy|>40. Proxies are scale/content dependent.')
