"""Character-owned immutable outfit snapshots; never updates base attributes."""
import json
import time
import uuid


def context(service, cid):
    c=service.get(cid,False)
    return {k:c[k] for k in ('id','name','attributes','references','preferences','advanced_updated_at','main_reference_id')}


def states(service,cid,offset=0):
    with service.repository.database.connect() as con:
        return [dict(id=r['id'],character_id=cid,name=r['name'],created=r['created'],**json.loads(r['snapshot_json']))
                for r in con.execute('SELECT * FROM character_clothing_states WHERE character_id=? ORDER BY created DESC LIMIT 25 OFFSET ?', (cid,max(0,int(offset))))]


def get_state(service,ident):
    with service.repository.database.connect() as con:
        r=con.execute('SELECT * FROM character_clothing_states WHERE id=?',(ident,)).fetchone()
    if not r: raise ValueError('Clothing State not found')
    return dict(id=r['id'],character_id=r['character_id'],name=r['name'],created=r['created'],**json.loads(r['snapshot_json']))


def save_state(service,cid,name,snapshot):
    c=context(service,cid)
    if not isinstance(name,str) or not name.strip() or len(name)>200: raise ValueError('State name required (max 200)')
    if set(snapshot.get('reference_ids',[]))-{r['id'] for r in c['references']}: raise ValueError('Reference belongs to another Character')
    ident=uuid.uuid4().hex
    with service.repository.database.transaction() as con:
        con.execute('INSERT INTO character_clothing_states VALUES(?,?,?,?,?)',(ident,cid,name.strip(),time.time(),json.dumps(snapshot,ensure_ascii=False)))
    return get_state(service,ident)
