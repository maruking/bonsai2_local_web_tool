"""Adapter for the existing standalone maintenance PowerShell, not a second scanner."""
import csv,json,shutil
from pathlib import Path
from backend.services.tool_process import tools

def read_csv(path):
    if not path.is_file():return []
    with path.open(encoding='utf-8-sig',newline='') as stream:return list(csv.DictReader(stream))

class MaintenanceAdapter:
    def __init__(self,output_root):self.output_root=Path(output_root)
    def run(self,config,storages,mode,ident,check):
        root=Path(config['maintenance_root']);scripts=root/'scripts';out=self.output_root/ident
        out.mkdir(parents=True,exist_ok=False)
        base=json.loads((root/'config/model_management.config.json').read_text(encoding='utf-8-sig'))
        base.pop('storage_catalog_path',None)  # This run uses the submitted config snapshot and targets.
        if 'workflow_roots' in config:base['workflow_roots']=config['workflow_roots']
        base.update(model_roots=[dict(Path=s['path'],StorageCode=s['code'],StorageTier=s['tier'],DefaultStatus='ACTIVE' if s['tier']=='ACTIVE' else 'COLD') for s in storages],data_dir=str(out/'data'),logs_dir=str(out/'logs'),reports_dir=str(out/'reports'),hash_candidate_group_by_size=True,metadata_only_storage_codes=[s['code'] for s in storages if s.get('metadata_only')])
        for folder in ('data','logs','reports'):(out/folder).mkdir()
        # CLI reports remain compatible exports. Copies seed incremental hashing and manual CLI flags.
        for name in ('hash_cache.csv','model_registry.csv'):
            rows={};fields=None
            sources=sorted([p for p in [root/'data'/name,*self.output_root.glob('*/data/'+name)] if p.is_file()],key=lambda p:p.stat().st_mtime)
            for source in sources:
                for row in read_csv(source):
                    fields=list(row);rows[row.get('Path') or row.get('CurrentPath')]=row
            if rows:
                with (out/'data'/name).open('w',encoding='utf-8-sig',newline='') as stream:
                    writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader();writer.writerows(rows.values())
        cfg=out/'config.json';cfg.write_text(json.dumps(base,ensure_ascii=False),encoding='utf-8-sig')
        entry='run_model_maintenance.ps1' if mode=='full' else 'scan_models.ps1'
        command=[config['powershell'],'-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File',str(scripts/entry),'-ConfigPath',str(cfg)]
        if mode=='quick':command.append('-IgnoreComfyGuard')
        check();completed=tools.run(command,timeout=config.get('process_timeout_seconds',7200),cwd=str(root))
        (out/'stdout.log').write_text(completed['stdout'],encoding='utf-8');(out/'stderr.log').write_text(completed['stderr'],encoding='utf-8')
        expected=out/'data'/('model_registry.csv' if mode=='full' else 'model_files.csv')
        # A guard may exit with code zero. It must never turn an old copied report into a new scan.
        if not (out/'data/model_files.csv').is_file() or not expected.is_file():raise ValueError('Maintenance skipped or produced no report; cached registry retained')
        if 'Model maintenance skipped.' in completed['stdout']:raise ValueError('ComfyUI guard skipped maintenance; cached registry retained')
        check()
        states=json.loads((out/'data/scan_status.json').read_text(encoding='utf-8-sig'))
        return dict(storages={s['StorageCode']:s['Availability'] for s in states},files=read_csv(out/'data/model_files.csv'),hashes={r['Path']:r for r in read_csv(out/'data/hash_cache.csv')},registry={r['CurrentPath']:r for r in read_csv(out/'data/model_registry.csv')},archives={r['ModelPath']:r['Reason'] for r in read_csv(out/'data/archive_candidates.csv')},reports=[str(p) for p in (out/'data').glob('*.csv')])
