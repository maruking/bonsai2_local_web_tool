"""Explicit public-data acquisition and atomic local dictionary build. Never runs on startup."""
import argparse,hashlib,json,os,sys,time,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'webui')]
from backend.services.storage import storage
HOME=storage.root('project_data')/'tag_dictionary'
UA={'User-Agent':'MARU-TagDictionary/1.0'}
def get_json(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers=UA),timeout=60) as response:return json.load(response)
def download(url, path, license, revision, expected=None):
    manifest=path.with_suffix(path.suffix+'.source.json')
    if path.exists() and manifest.exists():
        info=json.loads(manifest.read_text(encoding='utf-8'))
        if info['bytes']==path.stat().st_size and info['revision']==revision:return info
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+'.part')
    digest=hashlib.sha256();size=0
    with urllib.request.urlopen(urllib.request.Request(url,headers=UA),timeout=120) as response,temp.open('wb') as out:
        while block:=response.read(1024*1024):out.write(block);digest.update(block);size+=len(block)
    sha=digest.hexdigest()
    if expected and sha!=expected:raise ValueError('Public source hash mismatch: '+url)
    os.replace(temp,path)
    info=dict(url=url,revision=revision,license=license,sha256=sha,bytes=size,acquired_at=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),path=str(path))
    manifest.write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf-8')
    print('cached',path.name,size,flush=True);return info

def acquire():
    hf=get_json('https://huggingface.co/api/datasets/deepghs/site_tags')['sha']
    tree=get_json('https://huggingface.co/api/datasets/deepghs/site_tags/tree/'+hf+'?recursive=true&limit=1000')
    files=[]
    for site in ('danbooru.donmai.us','gelbooru.com'):
        for name in ('tags.csv','tag_aliases.csv'):
            relative=site+'/'+name
            entry=next(row for row in tree if row['path']==relative)
            files.append(dict(source='danbooru' if site.startswith('danbooru') else 'gelbooru',format='tags' if name=='tags.csv' else 'aliases',
                **download('https://huggingface.co/datasets/deepghs/site_tags/resolve/'+hf+'/'+relative,HOME/'raw'/hf/site/name,
                           'CC-BY-4.0 (deepghs/site_tags Dataset Card)',hf,entry.get('lfs',{}).get('oid'))))
    gh=get_json('https://api.github.com/repos/PYU224/tagdb-updater/commits/main')['sha']
    files.append(dict(source='danbooru',format='japanese',**download('https://raw.githubusercontent.com/PYU224/tagdb-updater/'+gh+'/dist/danbooru-ja.csv',HOME/'raw'/gh/'danbooru-ja.csv',
        'MIT (PYU224); upstream Danbooru wiki and boorutan/booru-japanese-tag MIT; translations may be machine-generated',gh)))
    notices=[('deepghs-card','https://huggingface.co/datasets/deepghs/site_tags/resolve/'+hf+'/README.md','CC-BY-4.0',hf),
             ('tagdb-license','https://raw.githubusercontent.com/PYU224/tagdb-updater/'+gh+'/LICENSE.txt','MIT',gh),
             ('tagdb-readme','https://raw.githubusercontent.com/PYU224/tagdb-updater/'+gh+'/README.md','MIT',gh),
             ('upstream-translation-license','https://raw.githubusercontent.com/boorutan/booru-japanese-tag/main/LICENSE','MIT','main (notice only)')]
    for name,url,license,revision in notices:download(url,HOME/'raw'/'notices'/(name+'.txt'),license,revision)
    anima=get_json('https://huggingface.co/api/models/circlestone-labs/Anima')['sha']
    files.append(dict(source='anima',format='anima',**download('https://huggingface.co/circlestone-labs/Anima/resolve/'+anima+'/README.md',HOME/'raw'/anima/'anima-card.md',
        'Model card factual tag specification; CircleStone Labs Non-Commercial model license (no weights copied)',anima)))
    from features.anima_prompt.tagger import model_path
    profiles=json.loads((ROOT/'config/features/anima_prompt.json').read_text(encoding='utf-8'))['tagger']['models']
    for model in ('eva02','swinv2'):
        folder='SmilingWolf_wd-eva02-large-tagger-v3' if model=='eva02' else 'SmilingWolf_wd-swinv2-tagger-v3'
        file=model_path(profiles[model])/'selected_tags.csv'
        if file.exists():
            stat=file.stat();side=HOME/'raw'/('wd14-'+model+'.source.json')
            cached=json.loads(side.read_text(encoding='utf-8')) if side.exists() else {}
            if cached.get('path')!=str(file) or cached.get('bytes')!=stat.st_size or cached.get('mtime_ns')!=stat.st_mtime_ns:
                cached=dict(path=str(file),url='https://huggingface.co/SmilingWolf/'+folder.replace('SmilingWolf_',''),revision='local selected_tags.csv',
                    license='Apache-2.0 (SmilingWolf v3 model cards)',sha256=hashlib.sha256(file.read_bytes()).hexdigest(),bytes=stat.st_size,mtime_ns=stat.st_mtime_ns,
                    acquired_at=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()))
                side.parent.mkdir(parents=True,exist_ok=True);side.write_text(json.dumps(cached,indent=2),encoding='utf-8')
            files.append(dict(source='wd14_'+model,format='wd14',**cached))
    HOME.mkdir(parents=True,exist_ok=True)
    (HOME/'sources.json').write_text(json.dumps(files,ensure_ascii=False,indent=2),encoding='utf-8')
    return files

def acquire_wiki():
    from backend.services.tag_wiki import build_wiki
    revision=get_json('https://huggingface.co/api/datasets/deepghs/danbooru_wikis_full')['sha']
    tree=get_json('https://huggingface.co/api/datasets/deepghs/danbooru_wikis_full/tree/'+revision+'?limit=1000')
    entry=next(row for row in tree if row['path']=='wiki_pages.csv')
    license='MIT (DeepGHS Wiki Dataset Card); source: Danbooru factual tag definitions'
    info=download('https://huggingface.co/datasets/deepghs/danbooru_wikis_full/resolve/'+revision+'/wiki_pages.csv',
        HOME/'raw'/revision/'wiki_pages.csv',license,revision,entry.get('lfs',{}).get('oid'))
    download('https://huggingface.co/datasets/deepghs/danbooru_wikis_full/resolve/'+revision+'/README.md',
        HOME/'raw'/revision/'README.md',license,revision)
    return build_wiki(HOME,info)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fetch',action='store_true',help='Fetch fixed public sources once, pinned to resolved revisions')
    parser.add_argument('--build',action='store_true',help='Build a new version and atomically publish only after validation')
    parser.add_argument('--wiki',action='store_true',help='Explicitly acquire and build the optional factual Wiki index')
    args=parser.parse_args()
    if not args.fetch and not args.build and not args.wiki:parser.error('Specify --fetch, --build and/or --wiki')
    if args.wiki:print(json.dumps(acquire_wiki(),ensure_ascii=False,indent=2))
    if args.fetch:acquire()
    if args.build:
        from backend.services.tag_dictionary import build_dictionary
        print(json.dumps(build_dictionary(HOME,json.loads((HOME/'sources.json').read_text(encoding='utf-8'))),ensure_ascii=False,indent=2))
