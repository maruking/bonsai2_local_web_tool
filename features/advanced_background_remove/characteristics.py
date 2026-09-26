"""Bounded observable proxies, never semantic segmentation or exact edge quality."""
import numpy as np
from PIL import Image

def analyze(image,settings):
    im=image.convert('RGBA');im.thumbnail((settings['sample_dimension'],settings['sample_dimension']),Image.Resampling.NEAREST)
    a=np.asarray(im).astype(np.int16);rgb=a[:,:,:3];alpha=a[:,:,3];h,w=alpha.shape
    border=np.zeros((h,w),bool);border[0]=border[-1]=True;border[:,0]=border[:,-1]=True
    present=alpha<settings['alpha_opaque_threshold'];clear=alpha<settings['alpha_transparent_threshold'];partial=(alpha>=settings['alpha_transparent_threshold'])&(alpha<settings['alpha_opaque_threshold'])
    opaque=~present;bg_clear=float(np.mean(clear[border]));has_alpha=bool(present.any());transparent=bool(bg_clear>.5)
    visible=alpha>=settings['alpha_transparent_threshold'];border_rgb=rgb[border&visible];mean=np.median(border_rgb,axis=0) if len(border_rgb) else np.array([255,255,255]);dist=np.max(np.abs(rgb-mean),axis=2)
    border_close=float(np.mean(np.max(np.abs(border_rgb-mean),axis=1)<35)) if len(border_rgb) else 0
    white=float(np.mean(np.min(border_rgb,axis=1)>225)) if len(border_rgb) else 0;black=float(np.mean(np.max(border_rgb,axis=1)<30)) if len(border_rgb) else 0
    foreground=visible & (dist>45) if not has_alpha else opaque
    occupancy=float(np.mean(foreground));touch=bool(np.mean(foreground[border])>.025)
    low_contrast=bool(not has_alpha and np.mean((dist>25)&(dist<=60))>.18)
    gx=np.abs(np.diff(rgb,axis=1)).mean(axis=2);gy=np.abs(np.diff(rgb,axis=0)).mean(axis=2)
    edge_density=float(((gx>50).sum()+(gy>50).sum())/max(1,gx.size+gy.size))
    # Count well-separated connected foreground islands on a <=384px sample.
    coarse=foreground[::4,::4];seen=np.zeros(coarse.shape,bool);components=0;ch,cw=coarse.shape;minimum=max(3,int(coarse.size*.004))
    for yy,xx in zip(*np.where(coarse&~seen)):
        if seen[yy,xx]:continue
        stack=[(int(yy),int(xx))];seen[yy,xx]=True;count=0
        while stack:
            y,x=stack.pop();count+=1
            for ny,nx in ((y-1,x),(y+1,x),(y,x-1),(y,x+1)):
                if 0<=ny<ch and 0<=nx<cw and coarse[ny,nx] and not seen[ny,nx]:seen[ny,nx]=True;stack.append((ny,nx))
        if count>=minimum:components+=1
    return dict(sample_size=list(im.size),alpha_already_present=has_alpha,transparent_background_likely=transparent,semi_transparent_pixels_likely=bool(partial.any()),plain_background_likely=bool(border_close>=settings['plain_border_ratio'] and not transparent),white_background_dominant=white>.65,black_background_dominant=black>.65,complex_background_likely=bool(border_close<settings['plain_border_ratio'] and not transparent),hair_like_fine_edge_likely=bool(edge_density>.11),multiple_subjects_likely=components>=2,subject_touches_edge=touch,low_contrast_foreground_background=low_contrast,small_foreground_occupancy=occupancy<settings['small_foreground_ratio'],foreground_occupancy_proxy=round(occupancy,5),border_similarity_proxy=round(border_close,5),edge_density_proxy=round(edge_density,5),transparent_ratio=round(float(clear.mean()),5),semi_transparent_ratio=round(float(partial.mean()),5),confidence='PROXY_ONLY; hair, subjects and object loss require visual review')
