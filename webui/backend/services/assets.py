"""Immutable file creation with durable intent journals and technical asset identity.
No delete/cleanup. Recovery inspection never changes files or business records.
"""
import datetime,hashlib,io,json,mimetypes,uuid
from pathlib import Path
from PIL import Image
from backend.services.storage import Storage,storage
from backend.services.database import DatabaseFactory
from backend.repositories.assets import AssetRepository
class AssetService:
    def __init__(self, database=None, roots=None):
        self.database=database or DatabaseFactory(storage.root('shared_data')/'maru_workbench.db')
        self.storage=roots or Storage();self.repository=AssetRepository(self.database)
        self.storage.roots.update({k:Path(v) for k,v in self.repository.roots().items()})
    def mount_root(self,path,prefix='downloads'):
        path=Path(path).resolve();ident=prefix+'_'+hashlib.sha256(str(path).encode()).hexdigest()[:16]
        self.repository.register_root(ident,str(path));self.storage.roots[ident]=path
        return ident
    def store_stream(self,chunks,root_id,suffix,*,relative_path=None,source='',role='result',kind='derived',max_bytes=None,parent_id=None):
        from backend.services.job_context import checkpoint
        ident=uuid.uuid4().hex;relative_path=relative_path or ident+suffix
        target=self.storage.resolve(root_id,relative_path);staging=self.storage.root('temp');staging.mkdir(parents=True,exist_ok=True)
        stage=staging/(ident+'.part');journal=staging/(ident+'.json')
        value=dict(id=ident,root_id=root_id,relative_path=relative_path,sha256='',mime=mimetypes.guess_type(relative_path)[0] or 'application/octet-stream',width=None,height=None,created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),source=source,role=role,kind=kind,status='pending')
        journal.write_text(json.dumps(value),encoding='utf-8')
        try:
            self.repository.add(value,parent_id);size=0;digest=hashlib.sha256()
            with stage.open('xb') as stream:
                for chunk in chunks:
                    checkpoint();size+=len(chunk)
                    if max_bytes is not None and size>max_bytes:raise ValueError('Streaming asset limit exceeded')
                    stream.write(chunk);digest.update(chunk)
            if not size:raise ValueError('Empty streaming asset')
            value['sha256']=digest.hexdigest()
            try:
                with Image.open(stage) as im:value.update(width=im.width,height=im.height,mime=Image.MIME.get(im.format,value['mime']))
            except OSError:pass
            self.repository.metadata(ident,value);checkpoint();self._finalize(stage,target)
            check=hashlib.sha256()
            with target.open('rb') as stream:
                for chunk in iter(lambda:stream.read(1024*1024),b''):checkpoint();check.update(chunk)
            if check.hexdigest()!=value['sha256']:raise ValueError('Finalized asset hash mismatch')
            self.repository.status(ident,'ready');value['status']='ready'
        except Exception as exc:
            value.update(status='failed',error=type(exc).__name__)
            try:self.repository.status(ident,'failed',type(exc).__name__)
            except Exception:pass
            journal.write_text(json.dumps(value),encoding='utf-8');raise
        journal.write_text(json.dumps(value),encoding='utf-8');return value
    def store_file(self,path,root_id,**options):
        path=Path(path)
        with path.open('rb') as stream:return self.store_stream(iter(lambda:stream.read(1024*1024),b''),root_id,path.suffix,**options)
    def _metadata(self, raw, relative):
        width=height=None;mime=mimetypes.guess_type(relative)[0] or 'application/octet-stream'
        try:
            with Image.open(io.BytesIO(raw)) as im:width,height=im.size;mime=Image.MIME.get(im.format,mime)
        except OSError:pass
        return dict(sha256=hashlib.sha256(raw).hexdigest(),mime=mime,width=width,height=height)
    def register_existing(self, root_id, relative_path, source='legacy', role='source', kind='original'):
        path=self.storage.resolve(root_id,relative_path);raw=path.read_bytes()
        old=self.repository.find(root_id,relative_path);meta=self._metadata(raw,relative_path)
        if old:
            if old['sha256']!=meta['sha256']:raise ValueError('Registered asset content changed')
            if old['source'].startswith('legacy-'):
                self.repository.classify_legacy(old['id'],role,kind)
                old.update(role=role,kind=kind)
            return old
        value=dict(id=uuid.uuid4().hex,root_id=root_id,relative_path=relative_path,**meta,
            created_at=datetime.datetime.fromtimestamp(path.stat().st_mtime,datetime.timezone.utc).isoformat(),source=source,role=role,kind=kind,status='ready')
        self.repository.add(value);return value
    def store_asset(self, raw, root_id, suffix, *, relative_path=None, source='', role='source', kind='original', parent_id=None):
        if not isinstance(raw,bytes) or not raw:raise ValueError('Empty asset')
        if not suffix.startswith('.') or not suffix[1:].isalnum():raise ValueError('Invalid suffix')
        ident=uuid.uuid4().hex;relative_path=relative_path or ident+suffix
        target=self.storage.resolve(root_id,relative_path)
        value=dict(id=ident,root_id=root_id,relative_path=relative_path,**self._metadata(raw,relative_path),
            created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),source=source,role=role,kind=kind,status='pending')
        staging=self.storage.root('temp');staging.mkdir(parents=True,exist_ok=True)
        journal=staging/(ident+'.json');stage=staging/(ident+'.part')
        journal.write_text(json.dumps(value),encoding='utf-8')
        try:
            with stage.open('xb') as out:out.write(raw)
            self.repository.add(value,parent_id)
            self._finalize(stage,target)
            if hashlib.sha256(target.read_bytes()).hexdigest()!=value['sha256']:raise ValueError('Finalized asset hash mismatch')
            self.repository.status(ident,'ready');value['status']='ready'
        except Exception as exc:
            value.update(status='failed',error=type(exc).__name__)
            try:self.repository.status(ident,'failed',type(exc).__name__)
            except Exception:pass
            journal.write_text(json.dumps(value),encoding='utf-8')
            raise
        journal.write_text(json.dumps(value),encoding='utf-8')
        return value
    def _finalize(self, stage, target):
        target.parent.mkdir(parents=True,exist_ok=True)
        # Exclusive creation: neither originals nor derivatives may be overwritten.
        with target.open('xb') as out, stage.open('rb') as src:
            import shutil
            shutil.copyfileobj(src,out)
        stage.unlink()
    def mark_reference_failure(self, ident, reason):
        self.repository.status(ident,'failed',reason)
    def get_asset(self, ident):return self.repository.get(ident)
    def get_metadata(self, ident):return self.get_asset(ident)
    def parent_id(self, ident):
        """Read cached provenance without touching Asset bytes or the filesystem."""
        with self.database.connect() as con:
            row=con.execute('SELECT parent_id FROM asset_relations WHERE child_id=? ORDER BY parent_id LIMIT 1',(ident,)).fetchone()
        return row['parent_id'] if row else None
    def find_registered(self, root_id, relative_path):
        """Read cached identity only, without file reads, registration or hashing."""
        row=self.repository.find(root_id,relative_path)
        return row['id'] if row else None
    def list_assets(self, limit=25, offset=0):
        """Bounded public metadata for feature asset pickers, without local paths."""
        rows=self.repository.list(limit=min(50,max(1,int(limit))),offset=max(0,int(offset)),status='ready')
        return [{k:r[k] for k in ('id','relative_path','mime','width','height','source','created_at')} for r in rows]
    def search_assets(self,query='',limit=25,offset=0):
        if not isinstance(query,str) or len(query)>200:raise ValueError('Invalid Asset search')
        rows=self.repository.search(query,min(50,max(1,int(limit))),max(0,int(offset)))
        return [{k:r[k] for k in ('id','relative_path','mime','width','height','source','created_at')} for r in rows]
    def resolve_asset(self, ident):
        value=self.get_asset(ident)
        if value['status']!='ready':raise ValueError('Asset is not ready')
        # Public locator has no absolute path or database handle.
        return {k:value[k] for k in ('id','root_id','relative_path','mime','sha256')}
    def file_path(self,ident):
        value=self.resolve_asset(ident)
        if value['root_id'] not in self.storage.roots:self.storage.roots.update({k:Path(v) for k,v in self.repository.roots().items()})
        return self.storage.resolve(value['root_id'],value['relative_path'])
    def read_bytes(self, ident):
        value=self.resolve_asset(ident)
        return self.storage.resolve(value['root_id'],value['relative_path']).read_bytes()
    def copy_asset(self, ident, root_id, *, role='source', kind='original', relative_path=None):
        value=self.get_asset(ident)
        return self.store_asset(self.read_bytes(ident),root_id,Path(value['relative_path']).suffix,relative_path=relative_path,source=ident,role=role,kind=kind,parent_id=ident)
    def inspect_incomplete(self):
        result=[]
        journal_roots={self.storage.root('temp'),self.database.path.parent/'asset-staging'}
        for path in sorted({p for root in journal_roots for p in root.glob('*.json')}):
            value=json.loads(path.read_text(encoding='utf-8'))
            try:row=self.repository.get(value['id'])
            except ValueError:row=None
            target=self.storage.resolve(value['root_id'],value['relative_path'])
            if not row or row['status']!='ready' or not target.is_file():
                result.append(dict(id=value['id'],status=row['status'] if row else 'orphan-intent',file_exists=target.is_file(),staged=path.with_suffix('.part').exists()))
        known={x['id'] for x in result}
        for row in self.repository.list(limit=-1):
            if row['id'] not in known and (row['status']!='ready' or not self.storage.resolve(row['root_id'],row['relative_path']).is_file()):result.append(dict(id=row['id'],status=row['status'],file_exists=False))
        return result

def for_legacy(database, **roots):
    # Test/legacy injection is explicit, never inferred from another feature module.
    temp=storage.root('temp') if Path(database).resolve()==(storage.root('shared_data')/'maru_workbench.db').resolve() else Path(database).parent/'asset-staging'
    return AssetService(DatabaseFactory(database),Storage(dict(temp=temp,**roots)))
