"""Public Instagram adapter. No login, cookie import, proxy rotation, or access bypass."""
import datetime as dt
import ipaddress
import json
from pathlib import Path
from backend.services.feature_config import FeatureConfig
from backend.services.storage import storage
import re
import socket
import subprocess
import sys
import threading
import time
import uuid
from urllib.parse import urlparse, urljoin
import requests

PROJECT=Path(__file__).resolve().parents[1]
CACHE={};LOCK=threading.Lock()
PREVIEWS=storage.root('media_previews')
MIMES={'image/jpeg':'.jpg','image/png':'.png','image/webp':'.webp','video/mp4':'.mp4','video/webm':'.webm','video/quicktime':'.mov','video/x-m4v':'.m4v'}
CONFIG=FeatureConfig('media_downloader',legacy='utilities.json',keys=('instagram_download_directory', 'instagram_max_media_bytes'))
def config():return CONFIG.read()
def normalize(url):
    if not isinstance(url,str) or len(url)>500:raise ValueError('Instagram投稿URLを指定してください。')
    p=urlparse(url)
    match=re.fullmatch(r'/(p|reel|tv)/([A-Za-z0-9_-]{3,80})/?',p.path)
    if p.scheme!='https' or p.netloc not in ('www.instagram.com','instagram.com') or not match:raise ValueError('https://www.instagram.com/p/... または /reel/... を指定してください。')
    return match[2]
def inspect(url):
    code=normalize(url)
    # Bound library retries and total wall time; a blocked Instagram request must not hang the UI.
    try:
        proc=subprocess.run([sys.executable,str(Path(__file__).resolve()),'inspect',code],capture_output=True,text=True,encoding='utf-8',timeout=35,creationflags=subprocess.CREATE_NO_WINDOW)
        if proc.returncode:raise ValueError('取得できません。投稿の公開状態、認証の要否、Instagram側の制限をご確認ください。')
        post=json.loads(proc.stdout)
    except (subprocess.TimeoutExpired,json.JSONDecodeError):raise ValueError('取得できません。Instagramへの接続が制限されたか、時間内に応答しませんでした。') from None
    if not isinstance(post,dict) or not isinstance(post.get('media'),list) or not post['media'] or any(not isinstance(m,dict) or m.get('type') not in ('Image','Video') or not isinstance(m.get('url'),str) for m in post['media']):
        raise ValueError('取得できません。取得可能なmediaがありません。')
    ident=uuid.uuid4().hex;post.update(id=ident,shortcode=code,source_url='https://www.instagram.com'+urlparse(url).path.rstrip('/')+'/',queried_at=time.time())
    with LOCK:
        for key in list(CACHE):
            if time.time()-CACHE[key]['queried_at']>1800:CACHE.pop(key)
        CACHE[ident]=post
    return {'id':ident,'shortcode':code,'media':[dict(index=i,**{k:m.get(k) for k in ('type','width','height','duration','file_size')}) for i,m in enumerate(post['media'])]}
def validate_media(url):
    p=urlparse(url);host=p.hostname or ''
    if p.scheme!='https' or p.username or p.password or p.port not in (None,443) or not any(host.endswith('.'+d) for d in ('cdninstagram.com','fbcdn.net')):raise ValueError('取得できません。許可されていないmedia配信先です。')
    for addr in socket.getaddrinfo(host,443,type=socket.SOCK_STREAM):
        if not ipaddress.ip_address(addr[4][0]).is_global:raise ValueError('Local/private network media URL blocked')
def save(body,preview=False):
    with LOCK:post=CACHE.get(body.get('id'))
    if not post or time.time()-post['queried_at']>1800:raise ValueError('URLを再解析してください。')
    indices=list(range(len(post['media']))) if body.get('all') else body.get('indices',[])
    if not isinstance(indices,list) or not indices or len(indices)>50 or any(type(i)!=int or not 0<=i<len(post['media']) for i in indices):raise ValueError('保存するmediaを選択してください。')
    dest=PREVIEWS if preview else Path(config()['instagram_download_directory'])
    if not dest.is_absolute() or str(dest).startswith('\\\\'):raise ValueError('保存先にはローカルの絶対パスを指定してください。')
    dest.mkdir(parents=True,exist_ok=True);limit=config()['instagram_max_media_bytes'];outputs=[]
    session=requests.Session();session.trust_env=False
    for i in dict.fromkeys(indices):
        media=post['media'][i];url=media['url'];response=None
        try:
            for _ in range(4):
                validate_media(url);response=session.get(url,stream=True,timeout=(10,30),allow_redirects=False)
                if response.is_redirect:
                    url=urljoin(url,response.headers.get('Location',''));response.close();continue
                response.raise_for_status();break
            else:raise ValueError('Too many media redirects')
            mime=response.headers.get('Content-Type','').split(';')[0]
            extension=MIMES.get(mime)
            if not extension:raise ValueError('Unsupported media format')
            stamp=dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
            name=uuid.uuid4().hex+extension if preview else post['shortcode']+'_'+stamp+f'_{i+1:02d}_'+uuid.uuid4().hex[:8]+extension
            final=dest/name;part=dest/(name+'.part');total=0;began=time.monotonic()
            try:
                with part.open('xb') as stream:
                    for chunk in response.iter_content(1024*256):
                        total+=len(chunk)
                        if total>limit or time.monotonic()-began>180:raise ValueError('Media size/time limit exceeded')
                        stream.write(chunk)
                if not total:raise ValueError('Empty media')
                part.rename(final)
            except Exception:
                part.unlink(missing_ok=True);raise
            metadata={'source_url':post.get('source_url'),'post_id':post.get('post_id',post['shortcode']),'shortcode':post['shortcode'],
                'media_type':media['type'],'media_index':i+1,'original_filename':Path(urlparse(media['url']).path).name,
                'downloaded_date':dt.datetime.now(dt.timezone.utc).isoformat(),'bytes':total,'content_type':mime,
                'width':media.get('width'),'height':media.get('height'),'duration':media.get('duration'),'reencoded':False}
            if not preview:final.with_suffix(final.suffix+'.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf-8')
            media['file_size']=total
            outputs.append({'path':str(final),'bytes':total,'index':i,'url':'/api/downloader/preview/'+name if preview else None,'metadata':metadata})
        except Exception as exc:
            session.close()
            return {'saved':outputs,'error':'取得できません: '+str(exc)[:400]}
        finally:
            if response is not None:response.close()
    session.close()
    return {'saved':outputs}

def preview_file(path):
    m=re.fullmatch(r'/api/downloader/preview/([a-f0-9]{32}\.(?:jpg|png|webp|mp4|webm|mov|m4v))',path)
    if m and (PREVIEWS/m[1]).is_file():return PREVIEWS/m[1]
def settings(body):
    if 'directory' in body:
        value=body['directory'];path=Path(value)
        if not isinstance(value,str) or not path.is_absolute() or str(path).startswith('\\\\'):raise ValueError('ローカルの絶対パスを指定してください。')
        cfg=config();cfg['instagram_download_directory']=str(path)
        with LOCK:CONFIG.write(cfg)
    return {'directory':config()['instagram_download_directory'],'authentication':'Public posts only; no login/session cookies'}
def action(body):
    if body.get('action')=='inspect':return inspect(body.get('url',''))
    if body.get('action')=='save':return save(body)
    if body.get('action')=='preview':
        PREVIEWS.mkdir(parents=True,exist_ok=True)
        for file in PREVIEWS.iterdir():
            if time.time()-file.stat().st_mtime>1800:
                try:file.unlink()
                except OSError:pass
        if sum(f.stat().st_size for f in PREVIEWS.iterdir())>1024**3:raise ValueError('Preview cache is full; retry after 30 minutes')
        return save(body,preview=True)
    if body.get('action')=='settings':return settings(body)
    raise ValueError('Unknown downloader operation')
def worker(code):
    import instaloader
    loader=instaloader.Instaloader(quiet=True,max_connection_attempts=1,request_timeout=12,download_comments=False,save_metadata=False)
    post=instaloader.Post.from_shortcode(loader.context,code)
    if post.owner_profile.is_private:raise ValueError('Private post requires authorized login; not supported here')
    if post.typename=='GraphSidecar':
        nodes=list(post.get_sidecar_nodes())
        edges=post._field('edge_sidecar_to_children','edges')
        media=[]
        for i,n in enumerate(nodes):
            raw=edges[i].get('node',{}) if i<len(edges) else {}
            media.append({'type':'Video' if n.is_video else 'Image','url':n.video_url if n.is_video else n.display_url,
                'thumbnail':n.display_url,'width':raw.get('dimensions',{}).get('width'),'height':raw.get('dimensions',{}).get('height'),'duration':raw.get('video_duration')})
    else:
        dims=post._node.get('dimensions',{})
        media=[{'type':'Video' if post.is_video else 'Image','url':post.video_url if post.is_video else post.url,
            'thumbnail':post.url,'width':dims.get('width'),'height':dims.get('height'),'duration':post.video_duration if post.is_video else None}]
    print(json.dumps({'post_id':str(post.mediaid),'media':media[:50]}))
if __name__=='__main__':worker(sys.argv[2])
