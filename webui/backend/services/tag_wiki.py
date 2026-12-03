"""Optional, rebuildable factual Wiki index. No images or user data are acquired."""
import csv,json,os,re,sqlite3,time,uuid
from contextlib import contextmanager
from pathlib import Path
from backend.services.tag_dictionary import TagDictionary,search_key,kana_variants

class TagWiki:
    def __init__(self,home=None):self.dictionary=TagDictionary(home);self.home=self.dictionary.home
    def pointer(self):
        file=self.home/'wiki-current.json'
        return json.loads(file.read_text(encoding='utf-8')) if file.exists() else None
    @contextmanager
    def connect(self):
        info=self.pointer()
        if not info:yield None;return
        file=self.home/info['file']
        if file.parent!=self.home:raise ValueError('Invalid Wiki index path')
        con=sqlite3.connect(file.as_uri()+'?mode=ro&immutable=1',uri=True);con.row_factory=sqlite3.Row
        con.execute('PRAGMA cache_size=-8192')
        try:yield con
        finally:con.close()
    def names(self,text):
        """Literal Japanese name matching, preserving query/source provenance."""
        key=search_key(text);keys=set(kana_variants(key))
        if len(key)<=16:
            for variant in kana_variants(key):keys.update(variant[:n] for n in range(max(2,(len(key)+1)//2),len(key)))
        with self.connect() as con:
            if con is None:return []
            rows=con.execute('SELECT DISTINCT title FROM names WHERE key IN ('+','.join('?'*len(keys))+') LIMIT 20',sorted(keys)).fetchall()
            return [r['title'] for r in rows]
    def search(self,description,terms,limit=12,conjunctive=False):
        words=list(dict.fromkeys(re.findall(r'[a-z]{3,}',search_key(description+' '+' '.join(terms)))))[:40]
        if not words:return []
        if conjunctive:
            groups=[list(dict.fromkeys(re.findall(r'[a-z]{3,}',search_key(term)))) for term in terms]
            query=' AND '.join('('+' OR '.join('"'+w+'"' for w in group)+')' for group in groups if group)
        else:query=' OR '.join('"'+word+'"' for word in words)
        if not query:return []
        with self.connect() as con:
            if con is None:return []
            return [dict(r) for r in con.execute('''SELECT title,description,bm25(definitions,8,1) AS score
                FROM definitions WHERE definitions MATCH ? ORDER BY score LIMIT ?''',(query,limit))]
    def definition(self,title):
        with self.connect() as con:
            if con is None:return ''
            row=con.execute('SELECT description FROM definitions WHERE title=? LIMIT 1',(title,)).fetchone()
            return row['description'] if row else ''

def build_wiki(home,file):
    home=Path(home);dictionary=TagDictionary(home);started=time.perf_counter()
    path=home/('wiki-'+time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6]+'.sqlite')
    con=sqlite3.connect(path)
    con.executescript('''PRAGMA journal_mode=OFF;PRAGMA synchronous=OFF;
      CREATE VIRTUAL TABLE definitions USING fts5(title,description,tokenize='porter unicode61');
      CREATE TABLE names(key TEXT,title TEXT,term TEXT,UNIQUE(key,title));CREATE INDEX wiki_name ON names(key);''')
    count=0;csv.field_size_limit(4*1024*1024)
    try:
        with dictionary.connect() as tags,Path(file['path']).open(encoding='utf-8-sig',newline='') as stream:
            reader=csv.DictReader(stream)
            if not {'title','body','other_names'}.issubset(reader.fieldnames or []):raise ValueError('Invalid Wiki CSV')
            for row in reader:
                # Names remain a lexical aid even if an old Wiki title is no
                # longer a current tag. Membership is always checked separately.
                try:names=json.loads(row['other_names'])
                except ValueError:names=[]
                if isinstance(names,list):
                    for name in names:
                        if isinstance(name,str) and re.search(r'[\u3040-\u30ff\u3400-\u9fff]',name):
                            for key in kana_variants(search_key(name)):
                                con.execute('INSERT OR IGNORE INTO names VALUES(?,?,?)',(key,row['title'],name))
                # Bind descriptions only to currently recorded Danbooru visual/meta tags.
                tag=tags.execute("SELECT name FROM tags INDEXED BY tag_source_key WHERE source='danbooru' AND key=? AND category IN ('general','meta') AND post_count>0 LIMIT 1",(search_key(row['title']),)).fetchone()
                if not tag:continue
                body=re.split(r'(?im)^h[1-6]\.\s|^\s*\*|^\s*!post',row['body'])[0].strip()[:1800]
                body=re.sub(r'\[\[([^]|]+)(?:\|([^]]*))?\]\]',lambda m:m[2] or m[1],body)
                body=re.sub(r'!https?://\S+','',body)
                if not body:continue
                con.execute('INSERT INTO definitions(title,description) VALUES(?,?)',(tag['name'],body));count+=1
        if count<1 or con.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('Empty/invalid Wiki index')
        con.commit();names=con.execute('SELECT count(*) FROM names').fetchone()[0];con.close()
        info=dict(file=path.name,count=count,names=names,source=file,dictionary_version=dictionary.pointer()['version'],
                  seconds=round(time.perf_counter()-started,3),bytes=path.stat().st_size,updated_at=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()))
        temp=home/('wiki-current-'+uuid.uuid4().hex+'.json');temp.write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(temp,home/'wiki-current.json')
        return info
    finally:con.close()
