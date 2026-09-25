"""Owner-only persistence for immutable evidence plus editable final decisions."""
import json
import time
import uuid
from backend.services.search import result, page
from .rules import canonical


class Repository:
    def __init__(self, database):
        self.database = database

    def create(self, qa, rules, source_hash, rule_hash, package, user_decision, notes):
        ident, now = uuid.uuid4().hex, time.time()
        with self.database.transaction() as con:
            con.execute('INSERT INTO quality_gate_runs(id,source_qa_id,source_version,source_hash,rule_version,rule_hash,created,updated,decision,user_decision,notes,qa_json,rule_json,package_json) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                        (ident, qa['id'], qa['version'], source_hash, rules['version'], rule_hash, now, now,
                         user_decision or package['decision'], user_decision, notes, canonical(qa), canonical(rules), canonical(package)))
        return self.get(ident)

    def get(self, ident):
        with self.database.connect() as con:
            row = con.execute('SELECT * FROM quality_gate_runs WHERE id=?', (ident,)).fetchone()
        if row is None:
            raise ValueError('Gate not found')
        item = dict(row)
        for key in ('qa', 'rule', 'package'):
            item[key] = json.loads(item.pop(key+'_json'))
        return item

    def save(self, ident, version, user_decision, notes):
        with self.database.transaction() as con:
            row = con.execute('SELECT version,package_json FROM quality_gate_runs WHERE id=?', (ident,)).fetchone()
            if row is None or row['version'] != version:
                raise ValueError('Gate changed; reopen before saving')
            base = json.loads(row['package_json'])
            con.execute('UPDATE quality_gate_runs SET user_decision=?,decision=?,notes=?,updated=?,version=version+1 WHERE id=?',
                        (user_decision, user_decision or base['decision'], notes, time.time(), ident))
        return self.get(ident)

    def search(self, query):
        clauses, args = [], []
        for word in query.text.split():
            clauses.append('instr(lower(decision||notes||qa_json||package_json),lower(?))>0')
            args.append(word)
        where = ' WHERE '+' AND '.join(clauses) if clauses else ''
        with self.database.connect() as con:
            rows = [dict(r) for r in con.execute('SELECT id,created,decision,notes,qa_json,package_json FROM quality_gate_runs'+where+' ORDER BY created DESC LIMIT ? OFFSET ?', (*args, query.limit+1, query.offset))]
        items = []
        for row in rows:
            qa, package = json.loads(row['qa_json']), json.loads(row['package_json'])
            c = qa.get('context', {})
            active = package['evaluated_issues']
            meta = dict(created=row['created'], decision=row['decision'], qa_decision=qa['decision'],
                        preview_asset_id=qa.get('preview_asset_id'), source_qa_id=qa['id'],
                        high_count=sum(i['effective_severity']=='HIGH' for i in active),
                        medium_count=sum(i['effective_severity']=='MEDIUM' for i in active),
                        character=c.get('character', {}).get('name', ''),
                        model=c.get('model', {}).get('filename') or c.get('prompt', {}).get('model_type', ''),
                        workflow=c.get('workflow', {}).get('name', ''))
            items.append(result('quality_gate', 'quality_gate', row['id'], qa.get('filename', qa['id']),
                                row['notes'] or row['decision'], 'quality_gate', metadata=meta))
        return page(items, query)


    def character_history(self,cid,offset=0):
     with self.database.connect() as con:
      rows=con.execute("SELECT id FROM quality_gate_runs WHERE json_extract(qa_json,'$.context.character.id')=? ORDER BY created DESC LIMIT 21 OFFSET ?",(cid,offset)).fetchall()
      counts={r[0]:r[1] for r in con.execute("SELECT decision,count(*) FROM quality_gate_runs WHERE json_extract(qa_json,'$.context.character.id')=? GROUP BY decision",(cid,))}
     return dict(items=[self.get(r['id']) for r in rows[:20]],counts=counts,next_offset=offset+20 if len(rows)>20 else None)
