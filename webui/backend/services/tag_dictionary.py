"""Local, read-only tag lookup. Rebuildable DB is separate from user records."""
import csv,json,os,re,sqlite3,time,unicodedata,uuid
from contextlib import contextmanager
from pathlib import Path
from backend.services.storage import storage
from backend.services.prompt_tags import anima_tag,LITERAL
CATEGORIES={'0':'general','1':'artist','3':'copyright','4':'character','5':'meta'}
JA=re.compile(r'[\u3040-\u30ff\u3400-\u9fff]')
def search_key(text):return ' '.join(unicodedata.normalize('NFKC',text).casefold().replace('_',' ').split())
def kana_variants(text):
    hira=''.join(chr(ord(c)-0x60) if '\u30a1'<=c<='\u30f6' else c for c in text)
    kata=''.join(chr(ord(c)+0x60) if '\u3041'<=c<='\u3096' else c for c in text)
    return sorted({text,hira,kata})
def dictionary_home():return storage.root('project_data')/'tag_dictionary'

class TagDictionary:
    def __init__(self,home=None):self.home=Path(home) if home else dictionary_home()
    def pointer(self):
        path=self.home/'current.json'
        if not path.exists():return None
        value=json.loads(path.read_text(encoding='utf-8'))
        file=self.home/value['file']
        if file.parent!=self.home or not file.is_file():return None
        return value
    @contextmanager
    def connect(self):
        pointer=self.pointer()
        if not pointer:raise ValueError('辞書未構築。scripts/update_tag_dictionary.py --fetch --build を実行してください。')
        con=sqlite3.connect((self.home/pointer['file']).as_uri()+'?mode=ro&immutable=1',uri=True)
        con.row_factory=sqlite3.Row;con.execute('PRAGMA cache_size=-8192')
        try:yield con
        finally:con.close()
    def status(self):
        value=self.pointer()
        from backend.services.tag_wiki import TagWiki
        return dict(available=bool(value),wiki=TagWiki(self.home).pointer(),**(value or {}))
    def _rows(self,con,ids):
        if not ids:return []
        found={r['id']:dict(r) for r in con.execute('SELECT * FROM tags WHERE id IN ('+','.join('?'*len(ids))+')',ids)}
        for item in found.values():
            terms=list(con.execute('SELECT term,kind,origin FROM terms WHERE tag_id=? AND kind<>\'canonical\' ORDER BY kind,term LIMIT 30',(item['id'],)))
            item['japanese']=[r['term'] for r in terms if r['kind']=='ja']
            item['aliases']=[r['term'] for r in terms if r['kind']=='alias']
            item['translation_sources']=list(dict.fromkeys(r['origin'] for r in terms if r['kind']=='ja'))
            if item['source']=='danbooru':
                # Cross-site spelling changes require a shared canonical/official-alias
                # key AND the same category. Ambiguous relationships are left unchanged.
                variants=con.execute('''SELECT DISTINCT g.name,g.anima_name FROM terms d INDEXED BY term_tag
                    JOIN terms a INDEXED BY term_key ON a.key=d.key JOIN tags g ON g.id=a.tag_id
                    WHERE d.tag_id=? AND d.kind IN ('canonical','alias') AND a.kind IN ('canonical','alias')
                    AND g.source='gelbooru' AND g.category=? AND g.post_count>0 LIMIT 2''',
                    (item['id'],item['category'])).fetchall()
                if len(variants)==1 and variants[0]['anima_name']!=item['anima_name']:
                    item['anima_name']=variants[0]['anima_name']
                    item['anima_basis']=dict(source='gelbooru',name=variants[0]['name'],relation='canonical/official alias')
        return [found[i] for i in ids if i in found]
    def search(self,text,source='',category='',limit=30,offset=0):
        started=time.perf_counter();key=search_key(str(text))[:200]
        limit=max(1,min(int(limit),100));offset=max(0,min(int(offset),1000))
        if not self.pointer():return dict(items=[],total=0,available=False,elapsed_ms=0)
        if not key:return dict(items=[],total=0,available=True,elapsed_ms=0)
        filters=[];args=[]
        if source:filters.append('t.source=?');args.append(source)
        if category:filters.append('t.category=?');args.append(category)
        condition=' AND '+' AND '.join(filters) if filters else ''
        wiki_ids=[]
        if JA.search(key) and len(key)<=16:
            from backend.services.tag_wiki import TagWiki
            for title in TagWiki(self.home).names(key):
                wiki_ids.extend(row['id'] for row in self.lookup(title,source,category))
            wiki_ids=list(dict.fromkeys(wiki_ids))[:60]
        with self.connect() as con:
            # Exact/prefix paths use the normalized-key B-tree; longer substrings use FTS5 trigram.
            union='SELECT tag_id,key,kind FROM terms WHERE key>=? AND key<?'
            params=[key,key+'\U0010ffff']
            if wiki_ids:
                union+=' UNION SELECT id,?,\'wiki\' FROM tags WHERE id IN ('+','.join('?'*len(wiki_ids))+')'
                params.extend([key,*wiki_ids])
            # A short explicitly entered Japanese term may differ in kana or
            # include a suffix missing from the translation (e.g. a compound noun).
            # This is lexical matching, never a fallback for whole questions.
            if JA.search(key) and len(key)<=16:
                keys=set(kana_variants(key))
                for variant in kana_variants(key):
                    keys.update(variant[:n] for n in range(max(2,(len(variant)+1)//2),len(variant)))
                union+=' UNION SELECT tag_id,key,kind FROM terms WHERE kind=\'ja\' AND key IN ('+','.join('?'*len(keys))+')'
                params.extend(sorted(keys))
            if len(key)>=3 and not (JA.search(key) and len(key)>12):
                union+=' UNION SELECT x.tag_id,x.key,x.kind FROM terms_fts f JOIN terms x ON x.id=f.rowid WHERE terms_fts MATCH ?'
                params.append('"'+key.replace('"','""')+'"')
            elif JA.search(key) and len(key)<3:
                union+=" UNION SELECT tag_id,key,kind FROM terms WHERE kind='ja' AND key LIKE ? ESCAPE '\\'"
                params.append('%'+key.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%')
            sql='WITH matched AS ('+union+''') SELECT t.id, MIN(CASE WHEN m.key=? THEN CASE m.kind WHEN 'canonical' THEN 0 WHEN 'alias' THEN 1 ELSE 2 END WHEN m.key LIKE ? THEN 3 ELSE 4 END) AS rank
                FROM matched m JOIN tags t ON t.id=m.tag_id WHERE 1=1'''+condition+' GROUP BY t.id ORDER BY rank,t.post_count DESC,t.source,t.name'
            values=[*params,key,key+'%',*args]
            total=con.execute('SELECT COUNT(*) FROM ('+sql+')',values).fetchone()[0]
            matches=list(con.execute(sql+' LIMIT ? OFFSET ?',(*values,limit,offset)))
            items=self._rows(con,[r['id'] for r in matches])
            for item,row in zip(items,matches):
                item['match_rank']=row['rank']
                if item['id'] in wiki_ids:item['matched_via']='Wiki別名'
        return dict(items=items,total=total,available=True,next_offset=offset+limit if total>offset+limit and offset+limit<=1000 else None,elapsed_ms=round((time.perf_counter()-started)*1000,2))
    def lookup(self,text,source='',category=''):
        """Exact lexical evidence for AI proposals, never semantic confirmation."""
        key=search_key(text);filters='';values=[key]
        if source:filters+=' AND t.source=?';values.append(source)
        if category:filters+=' AND t.category=?';values.append(category)
        with self.connect() as con:
            rows=con.execute('''SELECT t.id,MIN(CASE x.kind WHEN 'canonical' THEN 0 WHEN 'alias' THEN 1 ELSE 2 END) AS rank
                FROM terms x INDEXED BY term_key JOIN tags t ON t.id=x.tag_id WHERE x.key=?
                AND t.category NOT IN ('deprecated','unknown') AND (t.post_count>0 OR t.source='anima')'''+filters+'''
                GROUP BY t.id ORDER BY CASE WHEN t.post_count>0 OR t.source='anima' THEN 0 ELSE 1 END,rank,
                CASE t.source WHEN 'danbooru' THEN 0 WHEN 'gelbooru' THEN 1 ELSE 2 END,t.post_count DESC LIMIT 20''',values).fetchall()
            return self._rows(con,[row['id'] for row in rows])
    def literal_matches(self,text):
        """Japanese lexemes explicitly bounded by punctuation/particles in the
        original request. Metaphors supply retrieval anchors, not forced objects."""
        query=search_key(text)[:1200];variants=kana_variants(query);keys=set()
        for variant in variants:
            for chunk in re.findall(r'[\u3040-\u30ff\u3400-\u9fff]+',variant):
                for n in range(1,min(12,len(chunk))+1):keys.update(chunk[i:i+n] for i in range(len(chunk)-n+1))
        if not keys:return []
        keys=sorted(keys)[:12000];candidates=[]
        with self.connect() as con:
            candidates=[dict(r,origin_rank=0) for r in con.execute("SELECT DISTINCT x.key,x.term,t.name AS title FROM terms x INDEXED BY term_key JOIN tags t ON t.id=x.tag_id WHERE x.key IN ("+','.join('?'*len(keys))+") AND x.kind='ja' AND t.source='danbooru' AND t.category IN ('general','meta') AND t.post_count>0",keys)]
        primary_keys={key for r in candidates for key in kana_variants(r['key'])}
        from backend.services.tag_wiki import TagWiki
        with TagWiki(self.home).connect() as con:
            if con is not None:
                candidates.extend(dict(r,origin_rank=1) for r in con.execute('SELECT DISTINCT key,term,title FROM names WHERE key IN ('+','.join('?'*len(keys))+')',keys))
        results=[];seen=set();boundary='のはをがにでとへもや、。？！?!, \n\t'
        for candidate in sorted(candidates,key=lambda r:(-len(r['key']),r['origin_rank'])):
            key=candidate['key'];position=None;metaphor=False
            for variant in variants:
                start=variant.find(key)
                while start>=0:
                    end=start+len(key)
                    if (start==0 or variant[start-1] in boundary) and (end==len(variant) or variant[end] in boundary):
                        position=start;metaphor=bool(re.match(r'のよう|みたい|状',variant[end:]));break
                    start=variant.find(key,start+1)
                if position is not None:break
            if position is None:continue
            rows=self.lookup(candidate['title'],source='danbooru')
            if not rows:rows=[dict(name=candidate['title'],source='wiki_lexeme',category='lexeme')]
            for row in rows:
                if row['category']=='lexeme':
                    ident=search_key(row['name'])
                    if ident not in seen:
                        seen.add(ident);results.append(dict(row,literal=candidate['term'],position=position,explicit=False,metaphor=metaphor))
                    continue
                if row['category'] not in ('general','meta'):continue
                ident=search_key(row['name'])
                if ident in seen:continue
                seen.add(ident);results.append(dict(row,literal=candidate['term'],position=position,
                    explicit=len(key)>=2 and not metaphor and (position==0 or query[position-1] in '、,，・/／')
                        and (candidate['origin_rank']==0 or key not in primary_keys),metaphor=metaphor))
        return sorted(results,key=lambda r:(r['position'],-len(r['literal'])))[:25]
    def related(self,text,active=None,limit=25,source='',category=''):
        query=search_key(text)[:500]
        if not self.pointer():return []
        # Reverse-match bounded Japanese substrings / English phrase windows against the indexed vocabulary.
        keys=set()
        for chunk in re.findall(r'[\u3040-\u30ff\u3400-\u9fff]+',query):
            for n in (2,3,4,5,6,7,8):
                keys.update(chunk[i:i+n] for i in range(len(chunk)-n+1))
        words=re.findall(r'[a-z0-9@][a-z0-9@()\-/]*',query)
        for n in (1,2,3):keys.update(' '.join(words[i:i+n]) for i in range(len(words)-n+1))
        keys={k for k in keys if len(k)>=2}
        if not keys:return []
        keys=sorted(keys,key=lambda k:(-len(k),k))[:800]
        condition='';params=list(keys)
        if source:condition+=' AND t.source=?';params.append(source)
        else:condition+=" AND (t.source='anima' OR (t.source IN ('danbooru','gelbooru') AND t.post_count>0))"
        if category:condition+=' AND t.category=?';params.append(category)
        # Identity vocabulary often contains ordinary short Japanese words (e.g. an artist
        # translated as "tag"). Do not infer a requested identity from such substrings.
        condition+=" AND (t.category NOT IN ('artist','character','copyright') OR x.key=? OR length(x.key)>=4)"
        params.append(query)
        condition+=" AND (x.kind<>'ja' OR length(x.key)>=3 OR x.key=?)"
        params.append(query)
        with self.connect() as con:
            rows=con.execute('''SELECT t.id,MAX(length(x.key)) AS matched FROM terms x INDEXED BY term_key JOIN tags t ON t.id=x.tag_id
                WHERE x.key IN ('''+','.join('?'*len(keys))+')'+condition+'''
                GROUP BY t.id ORDER BY matched DESC,t.post_count DESC LIMIT 150''',params).fetchall()
            items=self._rows(con,[row['id'] for row in rows])
        unique={}
        for item in items:
            if item['category'] in ('deprecated','unknown'):continue
            ident=search_key(item['name'])
            if ident not in unique or item['source']=='gelbooru':unique[ident]=item
        return list(unique.values())[:min(limit,25)]
    def verify(self,text,natural=False):
        if natural:return [dict(text=text,status='自然言語')] if text.strip() else []
        chunks=re.split(r',\s*(?![^()]*\))(?![^<>]*>)',text)
        results=[]
        if not self.pointer():return [dict(text=s.strip(),status='未照合') for s in chunks if s.strip()]
        with self.connect() as con:
            for token in chunks[:100]:
                token=token.strip()
                if not token:continue
                if LITERAL.fullmatch(token):results.append(dict(text=token,status='未照合',note='重み・LoRA等を保護'));continue
                key=search_key(token.lstrip('@'))
                rows=con.execute('''SELECT t.source,t.name,t.category,x.kind FROM terms x JOIN tags t ON t.id=x.tag_id
                    WHERE x.key=? AND x.kind IN ('canonical','alias') ORDER BY CASE t.source WHEN 'gelbooru' THEN 0 WHEN 'danbooru' THEN 1 WHEN 'anima' THEN 2 ELSE 3 END LIMIT 12''',(key,)).fetchall()
                if token.startswith('@'):rows=[r for r in rows if r['category']=='artist']
                if not rows:results.append(dict(text=token,status='未照合'));continue
                formal=[r for r in rows if r['source'] in ('danbooru','gelbooru')]
                chosen=(formal or rows)[0]
                status=('Alias一致' if chosen['kind']=='alias' else '辞書確認済み') if formal else ('Anima固有タグ' if chosen['source']=='anima' else 'WD14認識対象')
                results.append(dict(text=token,status=status,sources=[dict(r) for r in rows]))
        return results

def build_dictionary(home,files):
    home=Path(home);home.mkdir(parents=True,exist_ok=True)
    started=time.perf_counter();version=time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]
    path=home/('tags-'+version+'.sqlite')
    con=sqlite3.connect(path)
    con.executescript('''PRAGMA journal_mode=OFF;PRAGMA synchronous=OFF;PRAGMA temp_store=FILE;PRAGMA cache_size=-32768;
      CREATE TABLE tags(id INTEGER PRIMARY KEY,source TEXT NOT NULL,name TEXT NOT NULL,key TEXT NOT NULL,category TEXT NOT NULL,raw_category TEXT,post_count INTEGER,anima_name TEXT NOT NULL,origin TEXT NOT NULL,UNIQUE(source,name));
      CREATE TABLE terms(id INTEGER PRIMARY KEY,tag_id INTEGER NOT NULL,key TEXT NOT NULL,term TEXT NOT NULL,kind TEXT NOT NULL,origin TEXT NOT NULL,UNIQUE(tag_id,key,kind));
      CREATE INDEX tag_source_key ON tags(source,key);CREATE INDEX term_key ON terms(key);CREATE INDEX term_tag ON terms(tag_id);CREATE INDEX term_kind_key ON terms(kind,key);
    ''')
    def add(source,name,category,count,origin,raw=''):
        if not name or '\x00' in name:raise ValueError('Invalid canonical tag')
        con.execute('INSERT OR IGNORE INTO tags(source,name,key,category,raw_category,post_count,anima_name,origin) VALUES(?,?,?,?,?,?,?,?)',
                    (source,name,search_key(name),category,str(raw),count,anima_tag(name,category),origin))
    def term(tag_id,value,kind,origin):
        if value.strip() and len(value)<=400:
            con.execute('INSERT OR IGNORE INTO terms(tag_id,key,term,kind,origin) VALUES(?,?,?,?,?)',(tag_id,search_key(value),value.strip(),kind,origin))
    try:
        for file in files:
            source,kind=file['source'],file['format'];origin=file['url']+'@'+file['revision']
            if file.get('bytes') is not None and Path(file['path']).stat().st_size!=file['bytes']:
                raise ValueError('Source file size changed; fetch/verify before rebuilding')
            with Path(file['path']).open(encoding='utf-8-sig',newline='') as stream:
                if kind=='tags':
                    reader=csv.DictReader(stream)
                    required={'name','category','post_count'} if source=='danbooru' else {'name','type','count'}
                    if not required.issubset(reader.fieldnames or []):raise ValueError('Invalid tags CSV')
                    for row in reader:
                        if row.get('is_deprecated')=='True':continue
                        raw=row.get('category',row.get('type',''))
                        cat=CATEGORIES.get(raw,'unknown') if source=='danbooru' else {'general':'general','artist':'artist','copyright':'copyright','character':'character','metadata':'meta','deprecated':'deprecated'}.get(raw,'unknown')
                        add(source,row['name'],cat,int(row.get('post_count',row.get('count',0))),origin,raw)
                elif kind=='wd14':
                    reader=csv.DictReader(stream)
                    if not {'name','category','count'}.issubset(reader.fieldnames or []):raise ValueError('Invalid WD14 CSV')
                    for row in reader:add(source,row['name'],{'0':'general','3':'copyright','4':'character','9':'rating'}.get(row['category'],'unknown'),int(row['count']),origin,row['category'])
                elif kind=='anima':
                    card=stream.read()
                    if 'Score tags are the only tags that use underscores' not in card:raise ValueError('Anima specification changed; review before import')
                    tags=['masterpiece','best quality','good quality','normal quality','low quality','worst quality',*[f'score_{i}' for i in range(1,10)],'newest','recent','mid','early','old','year 2024','year 2025','highres','absurdres','anime screenshot','jpeg artifacts','official art','safe','sensitive','nsfw','explicit','1girl','1boy','1other']
                    for name in tags:add(source,name,'meta' if name not in ('1girl','1boy','1other') else 'count',None,origin)
            if kind in ('tags','wd14','anima') and not con.execute('SELECT 1 FROM tags WHERE source=? LIMIT 1',(source,)).fetchone():
                raise ValueError('Empty source: '+source)
            con.commit()
        # Canonical keys, before adding aliases / translations. No whole-dictionary Python list.
        con.execute("INSERT INTO terms(tag_id,key,term,kind,origin) SELECT id,key,name,'canonical',origin FROM tags")
        for file in files:
            source,kind=file['source'],file['format'];origin=file['url']+'@'+file['revision']
            if kind not in ('aliases','japanese'):continue
            with Path(file['path']).open(encoding='utf-8-sig',newline='') as stream:
                if kind=='aliases':
                    reader=csv.DictReader(stream)
                    if reader.fieldnames!=['alias','tag']:raise ValueError('Invalid aliases CSV')
                    for row in reader:
                        if not row['alias'] or not row['tag']:continue
                        for target in con.execute('SELECT id FROM tags WHERE source=? AND name=?',(source,row['tag'])):
                            term(target[0],row['alias'],'alias',origin)
                else:
                    for row in csv.reader(stream):
                        if len(row)!=5:raise ValueError('Japanese CSV must have 5 columns')
                        name,category,count,aliases,japanese=row
                        if not JA.search(japanese):continue
                        # Translations enrich only existing same-source canonical tags; never invent formal tags.
                        targets=list(con.execute('SELECT id FROM tags WHERE source=? AND key=?',(source,search_key(name))))
                        for value in re.split(r'[,;|、]',japanese):
                            if JA.search(value):
                                for target in targets:term(target[0],value,'ja',origin)
            con.commit()
        con.executescript("CREATE VIRTUAL TABLE terms_fts USING fts5(key,content='terms',content_rowid='id',tokenize='trigram'); INSERT INTO terms_fts(terms_fts) VALUES('rebuild'); CREATE INDEX tag_source_category ON tags(source,category,post_count DESC);")
        if con.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('Dictionary integrity failed')
        counts={r[0]:r[1] for r in con.execute('SELECT source,count(*) FROM tags GROUP BY source')}
        if not counts or not con.execute('SELECT count(*) FROM terms').fetchone()[0]:raise ValueError('Empty dictionary; old version retained')
        details={kind:con.execute('SELECT count(*) FROM terms WHERE kind=?',(kind,)).fetchone()[0] for kind in ('alias','ja')}
        ja_tags=con.execute("SELECT count(DISTINCT tag_id) FROM terms WHERE kind='ja'").fetchone()[0]
        if any(f['format']=='japanese' for f in files) and not ja_tags:
            raise ValueError('No Japanese translations matched canonical tags')
        con.commit();con.close()
        info=dict(file=path.name,version=version,updated_at=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),counts=counts,terms=details,japanese_tags=ja_tags,bytes=path.stat().st_size,build_seconds=round(time.perf_counter()-started,3),sources=files)
        # Probe the staged database before publishing the pointer. Previous versions are retained.
        probe=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
        try:probe.execute("SELECT rowid FROM terms_fts WHERE terms_fts MATCH '"+'"watercolor"'+"' LIMIT 1").fetchall()
        finally:probe.close()
        temp=home/('current-'+uuid.uuid4().hex+'.json');temp.write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(temp,home/'current.json')
        return info
    except BaseException:
        con.close()
        raise
