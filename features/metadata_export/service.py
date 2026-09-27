"""Bounded Preview → IO Job → immutable local export directory."""
import datetime,json,re,time,uuid
from pathlib import Path
from backend.core.config import PROJECT
from backend.services.job_context import JobCancelled,JobInterrupted
from .collector import Collector,training_eligible
from .formatting import sidecar_name,txt_content,json_line,csv_manifest
from .repository import Repository
from .schema import SCHEMA,VERSION,FORMATS,FIELDS,PRESETS,TXT_MODES,MAX_ASSETS

def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def encode(value):return json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False)+'\n'

class Service:
    def __init__(self,database,assets,services,output_root=None):
        self.repository=Repository(database);self.assets=assets;self.collector=Collector(assets,services)
        self.output_root=Path(output_root or PROJECT/'exports/metadata').resolve()
    def normalize(self,b):
        ids=b.get('asset_ids')
        if not isinstance(ids,list) or not 1<=len(ids)<=MAX_ASSETS or any(not isinstance(x,str) or not re.fullmatch('[a-f0-9]{32}',x) for x in ids) or len(set(ids))!=len(ids):raise ValueError('Select 1–100 distinct Asset IDs')
        preset=b.get('preset','GENERAL_ARCHIVE')
        if preset not in PRESETS:raise ValueError('Unknown export preset')
        formats=b.get('formats',['JSON'])
        if not isinstance(formats,list) or not formats or len(formats)!=len(set(formats)) or any(x not in FORMATS for x in formats):raise ValueError('Select valid export formats')
        fields=b.get('fields',list(PRESETS[preset]))
        if not isinstance(fields,list) or len(fields)!=len(set(fields)) or any(x not in FIELDS for x in fields):raise ValueError('Invalid selected metadata fields')
        options=b.get('options') or {};collision=options.get('collision','RENAME');txt_mode=options.get('txt_mode','CAPTION');synthetic=options.get('include_synthetic',False)
        if collision not in ('SKIP','RENAME') or txt_mode not in TXT_MODES or type(synthetic) is not bool:raise ValueError('Invalid export options')
        notes=b.get('notes','')
        if not isinstance(notes,str) or len(notes)>4000:raise ValueError('Invalid notes')
        ident=b.get('export_id') or uuid.uuid4().hex
        if not isinstance(ident,str) or not re.fullmatch('[a-f0-9]{32}',ident):raise ValueError('Invalid Export ID')
        directory=(self.output_root/(datetime.datetime.now().strftime('%Y%m%d')+'-'+ident)).resolve()
        if not directory.is_relative_to(self.output_root):raise ValueError('Invalid export directory')
        return dict(id=ident,asset_ids=ids,preset=preset,formats=formats,fields=fields,options=dict(collision=collision,txt_mode=txt_mode,include_synthetic=synthetic),notes=notes,output_dir=str(directory))
    def plan(self,prepared):
        directory=Path(prepared['output_dir']);used=set();entries=[];warnings=[];exported_at=utc();count=dict(selected=len(prepared['asset_ids']),eligible=0,skipped=0,skipped_files=0,failed=0,json_files=0,txt_files=0,manifest_files=int('JSONL' in prepared['formats'])+int('CSV' in prepared['formats'])+1,snapshot_files=1)
        for ident in prepared['asset_ids']:
            try:
                collect_fields=set(prepared['fields'])|({'character'} if prepared['preset']=='TRAINING_DATASET' else set())
                doc,issues,reference=self.collector.collect(ident,collect_fields,exported_at)
                if 'character' not in prepared['fields']:doc['character']=None
                if prepared['preset']=='TRAINING_DATASET':
                    allowed,reason=training_eligible(reference,prepared['options']['include_synthetic'])
                    if not allowed:count['skipped']+=1;warnings.append(doc['source']['filename']+': '+reason);continue
                names={}
                for fmt,extension in (('JSON','.json'),('TXT','.txt')):
                    if fmt in prepared['formats']:
                        if fmt=='TXT' and not txt_content(doc,prepared['options']['txt_mode']).strip():
                            count['skipped_files']+=1;warnings.append(doc['source']['filename']+': TXT content unavailable; sidecar omitted');continue
                        name=sidecar_name(doc['source']['filename'],extension,used,prepared['options']['collision'],lambda candidate:(directory/candidate).exists())
                        if name:names[fmt]=name;count[fmt.lower()+'_files']+=1
                        else:count['skipped_files']+=1;warnings.append(doc['source']['filename']+': '+fmt+' sidecar collision skipped')
                entries.append(dict(asset_id=ident,doc=doc,names=names));warnings.extend(issues);count['eligible']+=1
            except Exception as exc:count['failed']+=1;warnings.append(ident+': '+str(exc))
        return dict(**prepared,exported_at=exported_at,entries=entries,counts=count,warnings=warnings)
    def preview(self,b):
        plan=self.plan(self.normalize(b))
        return {k:plan[k] for k in ('id','preset','formats','fields','options','output_dir','counts','warnings')}
    def prepare_job(self,b):return self.normalize(b)
    def run(self,ctx,prepared):
        started=time.monotonic();directory=Path(prepared['output_dir']);plan=self.plan(prepared)
        # An existing export directory is never reused, even when an ID is resubmitted.
        directory.mkdir(parents=True,exist_ok=False)
        counts=dict(plan['counts'],completed=0);counts.update(planned_json_files=counts['json_files'],planned_txt_files=counts['txt_files'],json_files=0,txt_files=0,manifest_files=0,snapshot_files=0)
        warnings=list(plan['warnings']);files=[];rows=[];status='SUCCESS';cancelled=None
        names=[item['doc']['source']['filename'] for item in plan['entries']]
        characters=[((item['doc'].get('character') or {}).get('data') or {}).get('name','') for item in plan['entries']]
        sidecars=[name for item in plan['entries'] for name in item['names'].values()]
        self.repository.create(dict(plan,job_id=ctx.id,counts=counts,warnings=warnings,search_text=' '.join(names+characters+sidecars)))
        snapshot_path=directory/'snapshot.jsonl'
        try:
            with snapshot_path.open('x',encoding='utf-8',newline='\n') as snapshot:
                files.append('snapshot.jsonl');counts['snapshot_files']=1
                for index,item in enumerate(plan['entries']):
                    try:
                        ctx.check();doc=item['doc']
                        for fmt,name in item['names'].items():
                            payload=encode(doc) if fmt=='JSON' else txt_content(doc,prepared['options']['txt_mode'])+'\n'
                            with (directory/name).open('x',encoding='utf-8',newline='\n') as out:out.write(payload)
                            files.append(name);counts[fmt.lower()+'_files']+=1
                        snapshot.write(json_line(doc));snapshot.flush();rows.append(doc);counts['completed']+=1
                        ctx.progress((index+1)*100/max(1,len(plan['entries'])),f"{counts['completed']} / {len(plan['entries'])} · skipped {counts['skipped']} · failed {counts['failed']}")
                    except (JobCancelled,JobInterrupted):raise
                    except Exception as exc:counts['failed']+=1;warnings.append(item['asset_id']+': '+str(exc));ctx.progress(None,f"{counts['completed']} completed, {counts['failed']} failed")
        except (JobCancelled,JobInterrupted) as exc:cancelled=exc;status='CANCELLED'
        for fmt,name in (('JSONL','manifest.jsonl'),('CSV','manifest.csv')):
            if fmt not in prepared['formats']:continue
            try:
                payload=''.join(json_line(row) for row in rows) if fmt=='JSONL' else csv_manifest(rows)
                with (directory/name).open('x',encoding='utf-8',newline='\n') as out:out.write(payload)
                files.append(name);counts['manifest_files']+=1
            except Exception as exc:counts['failed']+=1;warnings.append(name+': '+str(exc))
        if not cancelled:status='FAILED' if not counts['completed'] else 'PARTIAL' if counts['failed'] or counts['skipped'] or counts['skipped_files'] else 'SUCCESS'
        counts['manifest_files']+=1
        manifest=dict(schema='maru.metadata.export',schema_version=VERSION,export_id=prepared['id'],created=plan['exported_at'],completed=utc(),preset=prepared['preset'],formats=prepared['formats'],fields=prepared['fields'],options=prepared['options'],asset_count=len(rows),selection=prepared['asset_ids'],counts=counts,status=status,warnings=warnings,notes=prepared['notes'],files=files+['export_manifest.json'],duration_seconds=round(time.monotonic()-started,3),resume_supported=False)
        manifest_path=directory/'export_manifest.json'
        with manifest_path.open('x',encoding='utf-8',newline='\n') as out:out.write(encode(manifest))
        self.repository.finish(prepared['id'],status,counts,warnings,str(manifest_path),manifest['duration_seconds'])
        if cancelled:raise cancelled
        return dict(export_id=prepared['id'],status=status,counts=counts,warnings=warnings,files=manifest['files'],output_dir=str(directory),error='All selected Assets failed' if status=='FAILED' else None)
    def file(self,ident,name):
        record=self.repository.get(ident)
        if not record['manifest_path']:raise ValueError('Export is not complete')
        manifest=json.loads(Path(record['manifest_path']).read_text(encoding='utf-8'))
        if name not in manifest['files'] or Path(name).name!=name:raise ValueError('Export file not found')
        path=(Path(record['output_dir'])/name).resolve()
        if not path.is_relative_to(self.output_root) or not path.is_file():raise ValueError('Export file unavailable')
        return path
    def detail(self,ident):
        record=self.repository.get(ident)
        if record['manifest_path']:
            path=Path(record['manifest_path'])
            if path.is_file():record['files']=json.loads(path.read_text(encoding='utf-8')).get('files',[])
        return record
