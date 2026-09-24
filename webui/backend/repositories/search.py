"""Bounded structured queries for owner-provided SQL definitions."""
from backend.services.search import result,page
class StructuredProvider:
 def __init__(self,database,provider,feature,source,table,title,body,where='1',filters=None):
  self.database=database;self.provider=provider;self.feature=feature;self.source=source;self.table=table;self.title=title;self.body=body;self.where=where;self.filters=filters or {}
 def search(self,q):
  clauses=[self.where];args=[]
  for term in q.text.split():clauses.append('instr(lower('+self.body+'),lower(?))>0');args.append(term)
  for key,column in self.filters.items():
   if q.filters.get(key):clauses.append(column+'=?');args.append(q.filters[key])
  for key,op in [('date_from','>='),('date_to','<=')]:
   if q.filters.get(key):clauses.append('substr(created_at,1,10)'+op+'?');args.append(q.filters[key])
  sql='SELECT id,'+self.title+' AS title,substr('+self.body+',1,600) AS snippet FROM '+self.table+' WHERE '+' AND '.join(clauses)+' ORDER BY updated_at DESC,id LIMIT ? OFFSET ?'
  with self.database.connect() as con:rows=con.execute(sql,(*args,q.limit+1,q.offset)).fetchall()
  return page([result(self.provider,self.feature,r['id'],r['title'],r['snippet'],self.source) for r in rows],q)
