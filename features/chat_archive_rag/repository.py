import json,time,uuid,hashlib,re
from backend.services.search import result,page
class KnowledgeRepository:
 def __init__(self,database):self.database=database
 def previous(self,locator):
  with self.database.connect() as con:
   row=con.execute('SELECT * FROM knowledge_sources WHERE locator=?',(locator,)).fetchone();return dict(row) if row else None
 def replace(self,record,chunks,check=lambda:None):
  old=self.previous(record['locator']);ident=old['id'] if old else uuid.uuid4().hex;version=(old['version'] if old else 0)+1
  with self.database.transaction() as con:
   check()
   con.execute('INSERT INTO knowledge_sources VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET filename=excluded.filename,title=excluded.title,collection=excluded.collection,date=excluded.date,metadata_json=excluded.metadata_json,content_hash=excluded.content_hash,status=excluded.status,mtime=excluded.mtime,size=excluded.size,version=excluded.version,error=excluded.error,updated_at=excluded.updated_at',(ident,record['source_type'],record['locator'],record['filename'],record['title'],record['collection'],record.get('date'),json.dumps(record.get('metadata',{}),ensure_ascii=False),record['hash'],'ready',record.get('mtime'),record.get('size'),version,None,time.time()))
   con.execute('DELETE FROM knowledge_fts WHERE chunk_id IN (SELECT id FROM knowledge_chunks WHERE source_id=?)',(ident,));con.execute('DELETE FROM knowledge_chunks WHERE source_id=?',(ident,))
   for chunk in chunks:
    check();cid=hashlib.sha256((ident+':'+str(chunk['position'])+':'+chunk['hash']).encode()).hexdigest()[:32]
    con.execute('INSERT INTO knowledge_chunks VALUES(?,?,?,?,?,?,?,?,?)',(cid,ident,chunk['heading'],chunk['position'],chunk['text'],chunk['hash'],chunk['length'],chunk['token_estimate'],version))
    con.execute('INSERT INTO knowledge_fts VALUES(?,?,?)',(cid,record['title']+'\n'+chunk['text'],chunk['heading']))
   check()
  return ident
 def failed(self,record,error):
  old=self.previous(record['locator'])
  if not old:self.replace(record,[])
  with self.database.transaction() as con:con.execute("UPDATE knowledge_sources SET status='failed',error=?,updated_at=? WHERE locator=?",(error[:200],time.time(),record['locator']))
 def mark_missing(self,seen,source_type):
  with self.database.transaction() as con:
   for row in con.execute('SELECT id,locator FROM knowledge_sources WHERE source_type=?',(source_type,)):
    if row['locator'] not in seen:con.execute("UPDATE knowledge_sources SET status='missing',updated_at=? WHERE id=?",(time.time(),row['id']))
 def state(self,value=None):
  with self.database.connect() as con:
   if value is not None:con.execute('INSERT OR REPLACE INTO knowledge_index_state VALUES(?,?)',('refresh',json.dumps(value)))
   row=con.execute("SELECT value_json FROM knowledge_index_state WHERE id='refresh'").fetchone();return json.loads(row[0]) if row else {}
 def status(self):
  with self.database.connect() as con:
   counts={r[0]:r[1] for r in con.execute('SELECT status,count(*) FROM knowledge_sources GROUP BY status')}
   return {'sources':sum(counts.values()),'indexed_files':con.execute("SELECT count(*) FROM knowledge_sources WHERE source_type='chatgpt_markdown' AND status='ready'").fetchone()[0],'chunks':con.execute('SELECT count(*) FROM knowledge_chunks').fetchone()[0],'counts':counts,'last_refresh':self.state(),'provider':'SQLite FTS5 + literal substring fallback'}
 def sources(self,limit=25,offset=0):
  limit=min(50,max(1,int(limit)));offset=max(0,int(offset))
  with self.database.connect() as con:
   rows=[dict(r) for r in con.execute("SELECT id,source_type,filename,title,collection,date,status,version,error,(SELECT count(*) FROM knowledge_sources x WHERE x.content_hash=s.content_hash AND x.content_hash!='') AS duplicates FROM knowledge_sources s ORDER BY updated_at DESC,id LIMIT ? OFFSET ?",(limit+1,offset))]
  return {'items':rows[:limit],'next_offset':offset+limit if len(rows)>limit else None}
 def source(self,ident,offset=0):
  with self.database.connect() as con:
   s=con.execute('SELECT id,title,filename,source_type,collection,date,status,metadata_json FROM knowledge_sources WHERE id=?',(ident,)).fetchone()
   if not s:raise ValueError('Source unavailable')
   rows=[dict(r) for r in con.execute('SELECT id,heading,position,text,hash,length,token_estimate FROM knowledge_chunks WHERE source_id=? ORDER BY position LIMIT 21 OFFSET ?',(ident,max(0,int(offset))))]
   return {'source':dict(s),'chunks':rows[:20],'next_offset':int(offset)+20 if len(rows)>20 else None}
 def chunk(self,ident):
  with self.database.connect() as con:
   row=con.execute('SELECT c.*,s.title,s.filename,s.collection,s.source_type,s.status FROM knowledge_chunks c JOIN knowledge_sources s ON s.id=c.source_id WHERE c.id=?',(ident,)).fetchone()
   if not row:raise ValueError('Chunk no longer active; refresh results')
   return dict(row)
 def search(self,q):
  filters=["s.status='ready'"];args=[]
  for key,col in [('collection','collection'),('source_type','source_type'),('source_id','id')]:
   if q.filters.get(key):filters.append('s.'+col+'=?');args.append(q.filters[key])
  for key,op in [('date_from','>='),('date_to','<=')]:
   if q.filters.get(key):filters.append('substr(s.date,1,10)'+op+'?');args.append(q.filters[key])
  base=' FROM knowledge_chunks c JOIN knowledge_sources s ON s.id=c.source_id '
  select='SELECT c.id,c.source_id,c.heading,c.position,c.text,s.title,s.filename,s.source_type,s.collection'
  tokens=re.findall(r'[^\W_]+',q.text,re.UNICODE)[:24];mode='fts5_bm25';rows=[]
  with self.database.connect() as con:
   if tokens:
    match=(' OR ' if q.filters.get('retrieval') else ' AND ').join('"'+t.replace('"','""')+'"' for t in tokens)
    # Determine strategy before pagination so later pages do not restart fallback results.
    where=' WHERE knowledge_fts MATCH ? AND '+' AND '.join(filters)
    exists=con.execute('SELECT 1'+base+'JOIN knowledge_fts ON knowledge_fts.chunk_id=c.id'+where+' LIMIT 1',(match,*args)).fetchone()
    if exists:rows=con.execute(select+',bm25(knowledge_fts) AS score'+base+'JOIN knowledge_fts ON knowledge_fts.chunk_id=c.id'+where+' ORDER BY score,c.id LIMIT ? OFFSET ?',(match,*args,q.limit+1,q.offset)).fetchall()
    else:mode='substring'
   else:mode='substring'
   if mode=='substring':
    tests=["instr(lower(s.title||' '||c.heading||' '||c.text),lower(?))>0" for _ in tokens]
    parts=filters+(['('+(' OR ' if q.filters.get('retrieval') else ' AND ').join(tests)+')'] if tests else [])
    rows=con.execute(select+',NULL AS score'+base+'WHERE '+' AND '.join(parts)+' ORDER BY s.updated_at DESC,c.position,c.id LIMIT ? OFFSET ?',(*args,*tokens,q.limit+1,q.offset)).fetchall()
  items=[result('archive','chat_archive_rag',r['id'],r['title'],r['text'],r['source_type'],r['score'],mode,{'source_id':r['source_id'],'filename':r['filename'],'heading':r['heading'],'position':r['position'],'collection':r['collection']}) for r in rows]
  return page(items,q)
