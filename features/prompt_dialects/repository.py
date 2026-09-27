"""B-11 conversion history. Prompt Library remains owner of Prompt records."""
import json,time,uuid
from backend.services.search import result,page


class Repository:
    def __init__(self,database):self.database=database
    def save(self,item):
        ident=uuid.uuid4().hex
        with self.database.transaction() as con:
            con.execute('''INSERT INTO prompt_dialect_conversions
                (id,created,source_type,media_type,dialect_id,dialect_version,source_intent_json,relations_json,
                 prompt,negative,avoid,user_edited,notes,prompt_id,model_id,character_id,tags_json)
                 VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                (ident,time.time(),item['intent']['source_type'],item['intent']['media_type'],item['dialect_id'],item['dialect_version'],
                 json.dumps(item['intent'],ensure_ascii=False),json.dumps(item['intent']['relations'],ensure_ascii=False),
                 item['prompt'],item['negative'],item['avoid'],int(item['user_edited']),item['notes'],item.get('prompt_id'),
                 item.get('model_id'),item.get('character_id'),json.dumps(item['tags'],ensure_ascii=False)))
        return self.get(ident)
    def get(self,ident):
        with self.database.connect() as con:row=con.execute('SELECT * FROM prompt_dialect_conversions WHERE id=?',(ident,)).fetchone()
        if not row:raise ValueError('Conversion not found')
        item=dict(row);item['source_intent']=json.loads(item.pop('source_intent_json'));item['relations']=json.loads(item.pop('relations_json'));item['tags']=json.loads(item.pop('tags_json'))
        return item
    def history(self,query='',limit=20,offset=0):
        with self.database.connect() as con:
            rows=con.execute('''SELECT id FROM prompt_dialect_conversions WHERE instr(lower(dialect_id||prompt||negative||avoid||notes||tags_json||relations_json),lower(?))>0
                ORDER BY created DESC,id DESC LIMIT ? OFFSET ?''',(query,min(50,max(1,int(limit))),max(0,int(offset)))).fetchall()
        return [self.get(row['id']) for row in rows]
    def search(self,q):
        sql='';args=[]
        for word in q.text.split():
            sql+=' AND instr(lower(dialect_id||prompt||negative||avoid||notes||tags_json||relations_json),lower(?))>0';args.append(word)
        with self.database.connect() as con:
            rows=con.execute('SELECT id,created,dialect_id,media_type,prompt,character_id,model_id FROM prompt_dialect_conversions WHERE 1=1'+sql+' ORDER BY created DESC,id DESC LIMIT ? OFFSET ?',(*args,q.limit+1,q.offset)).fetchall()
        return page([result('prompt_dialects','prompt_dialects',r['id'],r['dialect_id']+' · '+r['media_type'],r['prompt'][:200],
                            'prompt_dialects',metadata=dict(created=r['created'],character_id=r['character_id'],model_id=r['model_id'])) for r in rows],q)
