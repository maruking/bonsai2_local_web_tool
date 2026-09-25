"""Workflow-owned read contract. Consumers never query Workflow tables directly."""
class WorkflowPublicService:
    def __init__(self, service):
        self.service = service
    def references(self):
        with self.service.repository.database.connect() as con:
            return [dict(r) for r in con.execute('''SELECT m.id AS reference_id,m.workflow_id,w.name AS workflow_name,
                m.raw_filename,m.normalized_filename,m.type,m.source_node_id,m.source_node_type
                FROM workflow_models m JOIN workflows w ON w.id=m.workflow_id WHERE w.status='READY' ''')]
    def on_changed(self, callback):
        self.service.change_listeners.append(callback)

    def search(self, query):
        return self.service.repository.search(query)
    def analysis_source(self, ident):
        import hashlib
        from pathlib import Path
        from .structure import structure
        row=self.service.repository.detail(ident)
        path=Path(row['full_path']).resolve()
        if not path.is_relative_to(self.service.root()) or not path.is_file():raise ValueError('Original workflow unavailable')
        if path.stat().st_size>self.service.config()['max_file_bytes']:raise ValueError('Workflow exceeds size limit')
        raw=path.read_bytes()
        return dict(record={k:row[k] for k in ('id','name','workflow_type','category','relative_path','status','sha256','usage_summary','notes','warnings','known_issues')},sha256=hashlib.sha256(raw).hexdigest(),**structure(raw,path.name))
    def current_hash(self, ident):
        import hashlib
        from pathlib import Path
        row=self.service.repository.detail(ident);path=Path(row['full_path']).resolve()
        if not path.is_relative_to(self.service.root()) or not path.is_file():raise ValueError('Original workflow unavailable')
        if path.stat().st_size>self.service.config()['max_file_bytes']:raise ValueError('Workflow exceeds size limit')
        return hashlib.sha256(path.read_bytes()).hexdigest()
