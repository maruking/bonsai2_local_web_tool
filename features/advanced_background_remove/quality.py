"""Observable matte proxies only; human review remains authoritative."""
import io
import numpy as np
from PIL import Image

def metrics(result):
    alpha=np.asarray(result.convert('RGBA').getchannel('A').resize((min(384,result.width),min(384,result.height)),Image.Resampling.NEAREST),dtype=np.float32)
    gy=np.abs(np.diff(alpha,axis=0));gx=np.abs(np.diff(alpha,axis=1))
    roughness=((float(gx.mean()) if gx.size else 0)+(float(gy.mean()) if gy.size else 0))/510
    return dict(transparent_ratio=round(float((alpha<16).mean()),5),matte_coverage_ratio=round(float((alpha>=128).mean()),5),semi_transparent_ratio=round(float(((alpha>=16)&(alpha<250)).mean()),5),alpha_edge_roughness_proxy=round(roughness,5),metric_basis='sampled alpha; not a quality score')

def edge_zoom(result):
    im=result.convert('RGBA');alpha=np.asarray(im.getchannel('A').resize((min(384,im.width),min(384,im.height)),Image.Resampling.NEAREST),dtype=np.int16)
    gx=np.zeros_like(alpha);gy=np.zeros_like(alpha);gx[:,1:]=np.abs(np.diff(alpha,axis=1));gy[1:,:]=np.abs(np.diff(alpha,axis=0));candidate=(gx+gy).argmax();y,x=np.unravel_index(candidate,alpha.shape)
    cx=round(x*im.width/alpha.shape[1]);cy=round(y*im.height/alpha.shape[0]);radius=max(16,min(im.width,im.height)//8)
    crop=im.crop((max(0,cx-radius),max(0,cy-radius),min(im.width,cx+radius),min(im.height,cy+radius)));crop.thumbnail((512,512),Image.Resampling.NEAREST)
    return crop.resize((max(1,crop.width*2),max(1,crop.height*2)),Image.Resampling.NEAREST)

def png(im):
    out=io.BytesIO();im.save(out,format='PNG');return out.getvalue()
