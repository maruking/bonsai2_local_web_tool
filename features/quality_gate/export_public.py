"""Saved Gate for known QA IDs; no rule evaluation."""
def for_qa_ids(service, qa_ids):
    if not qa_ids:return None
    with service.repository.database.connect() as con:
        row=con.execute('SELECT id FROM quality_gate_runs WHERE source_qa_id IN ('+','.join('?' for _ in qa_ids)+') ORDER BY updated DESC,id DESC LIMIT 1',qa_ids).fetchone()
    return service.repository.get(row['id']) if row else None
