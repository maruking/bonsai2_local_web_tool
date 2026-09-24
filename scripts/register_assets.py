"""Register legacy files in place; read-only reconciliation by default."""
import argparse,json,sys,datetime
from pathlib import Path
PROJECT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(PROJECT/'webui'))
from backend.services.assets import AssetService
from backend.public import prompts,characters,workbench

def prompt_records():
    offset=0
    while True:
        page=prompts.search_prompts({'limit':200,'offset':offset})
        yield from page['records']
        if page.get('next_offset') is None:return
        offset=page['next_offset']

def character_records():
    offset=0
    while True:
        records=characters.list_characters(limit=200,offset=offset)
        yield from records
        if len(records)<200:return
        offset+=len(records)

def referenced_paths():
    used=set()
    for record in prompt_records():
        for version in [record,*prompts.get_versions(record['id'])]:
            if version.get('reference'):used.add(('prompt_assets',version['reference']))
            used.update(('prompt_assets',a['path']) for a in version.get('assets',[]))
    for character in character_records():
        used.update(('characters',r['asset']) for r in character['references'])
        used.update(('characters',r['asset']) for r in character['dataset_items'] if r['asset'])
    return used

def legacy_plan(service):
    entries=[];roles={}
    for record in prompt_records():
        for version in [record,*prompts.get_versions(record['id'])]:
            if version.get('reference'):roles[version['reference']]='reference_image'
            for asset in version.get('assets',[]):roles[asset['path']]=asset['role']
    for root in ('prompt_assets','characters','jobs','image_tools'):
        for file in sorted(service.storage.root(root).rglob('*')):
            if not file.is_file():continue
            relative=file.relative_to(service.storage.root(root)).as_posix()
            if root=='jobs' and not (file.name.startswith('original.') or file.name in ('image.png','extracted.txt')):continue
            if root=='image_tools' and file.name not in ('original.bin','input.png','preview.png'):continue
            derived=(root=='jobs' and not file.name.startswith('original.')) or (root=='image_tools' and file.name!='original.bin')
            role=roles.get(relative,'legacy') if root=='prompt_assets' else 'legacy'
            if role in ('reference_image','wd14_scores','generated_video'):derived=True
            entries.append(dict(root_id=root,relative_path=relative,source='legacy-'+root,role=role,kind='derived' if derived else 'original'))
    return entries

def audit(service):
    used=referenced_paths();missing=[];changed=[];unreferenced=[]
    for row in service.repository.list(limit=-1):
        path=service.storage.resolve(row['root_id'],row['relative_path'])
        if not path.is_file():missing.append(row['id']);continue
        import hashlib
        if hashlib.sha256(path.read_bytes()).hexdigest()!=row['sha256']:changed.append(row['id'])
        if row['root_id'] in ('prompt_assets','characters') and (row['root_id'],row['relative_path']) not in used:unreferenced.append(row['id'])
    return dict(incomplete=service.inspect_incomplete(),missing=missing,changed=changed,unreferenced=unreferenced)
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    service=AssetService();plan=legacy_plan(service)
    report=PROJECT/'results/stage4-asset-registration-plan.json'
    if args.apply:
        report.write_text(json.dumps(plan,indent=2),encoding='utf-8')
        for entry in plan:service.register_existing(**entry)
    result=dict(planned=len(plan),apply=args.apply,audit=audit(service))
    print(json.dumps(result,indent=2))
    (PROJECT/'results/stage4-asset-audit.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
