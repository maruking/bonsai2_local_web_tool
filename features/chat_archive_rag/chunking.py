"""Small Markdown reader: literal text, heading/turn/paragraph/fence boundaries."""
import re,hashlib,math,json
def parse(text,filename,target=1800):
 metadata={};lines=text.splitlines();start=0
 if lines and lines[0].strip()=='---':
  for i,line in enumerate(lines[1:101],1):
   if line.strip()=='---':start=i+1;break
   key,sep,value=line.partition(':')
   if sep and key.strip().lower() in ('title','date','project','tags','source'):
    value=value.strip().strip('"').strip("'")
    if key.strip().lower()=='tags':value=[v.strip().strip('"').strip("'") for v in value.strip('[]').split(',') if v.strip()]
    metadata[key.strip().lower()]=value
 heading=[];blocks=[];pending=[];fence=None;current='';title=metadata.get('title')
 def flush():
  if pending:blocks.append((current,'\n'.join(pending)));pending.clear()
 for line in lines[start:]:
  match=re.match(r'^\s*(`{3,}|~{3,})',line)
  if match:
   if fence is None:flush();fence=match[1][0];pending.append(line);continue
   if match[1][0]==fence:pending.append(line);fence=None;flush();continue
  if fence:pending.append(line);continue
  h=re.match(r'^(#{1,6})\s+(.+)',line)
  turn=re.match(r'^(?:\*\*)?(User|Assistant|ユーザー|アシスタント)(?:\*\*)?\s*[:：]?\s*$',line,re.I)
  if h:
   flush();level=len(h[1]);heading=heading[:level-1]+[h[2]];current=' / '.join(heading)
   if level==1 and not title:title=h[2]
   pending.append(line)
  elif turn:flush();current=' / '.join(heading+[turn[1]]);pending.append(line)
  elif not line.strip():flush()
  else:pending.append(line)
 flush();chunks=[];buffer='';head=''
 for h,block in blocks:
  # Keep fenced code intact, including oversized blocks. Retrieval may excerpt with explicit budget.
  if buffer and (len(buffer)+len(block)>target or (h!=head and not re.search(r'User|Assistant|ユーザー|アシスタント',h,re.I))):
   chunks.append((head,buffer));buffer=''
  head=h if not buffer else head;buffer+=(('\n\n' if buffer else '')+block)
 if buffer:chunks.append((head,buffer))
 return {'title':title or filename,'metadata':metadata,'chunks':[{'heading':h,'position':i,'text':t,'hash':hashlib.sha256(t.encode()).hexdigest(),'length':len(t),'token_estimate':math.ceil(len(t.encode())/3)} for i,(h,t) in enumerate(chunks)]}
