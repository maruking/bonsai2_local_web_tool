"""Shared decoding with explicit caller-owned upload policy."""
from dataclasses import dataclass
from pathlib import Path
import base64,io,warnings
from PIL import Image,ImageOps
@dataclass(frozen=True)
class UploadPolicy:
    max_bytes:int
    max_pixels:int
    formats:tuple=('PNG','JPEG','WEBP')
def filename(value):
    if not isinstance(value,str) or not value or len(value)>240 or any(c in value for c in '/\\\x00') or any(ord(c)<32 for c in value):raise ValueError('Invalid filename')
    return value
def decode_base64(value, limit):
    if not isinstance(value,str) or len(value)>4*((limit+2)//3)+4:raise ValueError('Upload too large')
    try:raw=base64.b64decode(value,validate=True)
    except (ValueError,TypeError):raise ValueError('Invalid image encoding') from None
    if not 0<len(raw)<=limit:raise ValueError('Upload size limit exceeded')
    return raw
def decode_image(raw, policy):
    if not 0<len(raw)<=policy.max_bytes:raise ValueError('Upload size limit exceeded')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error',Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as source:
                if source.format not in policy.formats or source.width*source.height>policy.max_pixels:raise ValueError('Unsupported or oversized image')
                fmt=source.format;source.load();size=source.size
                im=ImageOps.exif_transpose(source).convert('RGBA')
        return im,{'mime':Image.MIME.get(fmt,'application/octet-stream'),'format':fmt,'width':size[0],'height':size[1]}
    except (OSError,Image.DecompressionBombError,Image.DecompressionBombWarning):raise ValueError('Invalid image') from None
def preview(raw, policy, dimension=1024):
    im,metadata=decode_image(raw,policy);im.thumbnail((dimension,dimension));out=io.BytesIO();im.save(out,format='PNG')
    return out.getvalue()
