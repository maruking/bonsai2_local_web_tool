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
