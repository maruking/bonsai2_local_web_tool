import {copy} from '/frontend/shared/clipboard.js';

export const tagText = (row, format) => format === 'booru' ? row.name : row.anima_name;
export const selectedText = (rows, format) => [...new Set(rows.map(row => tagText(row, format)))].join(', ');
export const appendTags = (before, tags) => before + (before.trim() && tags ? '\n' : '') + tags;
const el = (tag, text) => {const node = document.createElement(tag); if (text !== undefined) node.textContent = text; return node;};

export function setupDictionary(context, field, insert) {
  const node = name => field('dictionary-' + name);
  const selected = new Map();
  let results = [], next, version = 0, activeQuery;
  const key = row => row.source + '/' + row.id;
  const notice = text => {node('notice').textContent = text;};
  const text = () => selectedText([...selected.values()], node('format').value);
  function draw() {
    node('selected').replaceChildren(...[...selected.values()].map(row => {
      const button = el('button', tagText(row, node('format').value) + ' · ' + row.source + ' ×');
      button.type = 'button';button.setAttribute('aria-label', row.name + 'の選択解除');
      button.onclick = () => {selected.delete(key(row));draw();};return button;
    }));
    node('results').replaceChildren(...results.map(row => {
      const box = el('article');box.className = 'anima-dictionary-row';
      const label = el('label'), check = el('input');check.type = 'checkbox';check.checked = selected.has(key(row));
      check.setAttribute('aria-label', row.source + ' ' + row.name + 'を選択');
      check.onchange = () => {if(check.checked)selected.set(key(row),row);else selected.delete(key(row));draw();};
      label.append(check, el('strong', row.name));
      const button = el('button', 'Copy');button.type='button';button.setAttribute('aria-label', row.source + ' ' + row.name + 'をコピー');
      button.onclick = async () => {try {await copy(tagText(row,node('format').value));notice('コピーしました。');} catch(e){notice(e.message);}};
      box.append(label,button,el('p', [row.japanese.join(' / '),row.source,row.category,
        row.post_count == null ? '' : row.post_count.toLocaleString() + ' posts'].filter(Boolean).join(' · ')),
        el('p','Anima: ' + row.anima_name + (row.anima_basis ? '（Gelbooru・正式別名関係）' : '')));
      if(row.aliases.length)box.append(el('p','Alias: ' + row.aliases.join(', ')));
      if(row.matched_via)box.append(el('p',row.matched_via));
      if(row.matched_sources)box.append(el('p','収録確認: ' + row.matched_sources.join(' / ')));
      if(row.match_reason)box.append(el('p','AI適合候補: ' + row.match_reason));
      if(row.definition){const details=el('details');details.append(el('summary','Wiki定義（意味の参考）'),el('p',row.definition));box.append(details);}
      return box;
    }));
  }
  async function search(more=false) {
    const mine=++version;
    if(!more)activeQuery={q:node('query').value,source:node('source').value,category:node('category').value,mode:node('mode').value||'cpu'};
    notice('検索中…');node('more').hidden=true;
    if(!more){results=[];draw();node('count').textContent='検索中…';}
    node('submit').disabled=true;
    try {
      const ai=activeQuery.mode==='ai';
      const data=ai?await context.api('/api/anima_prompt/dictionary/search',{query:activeQuery.q,source:activeQuery.source,category:activeQuery.category})
        :await context.api('/api/anima_prompt/dictionary?' + new URLSearchParams({...activeQuery,offset:more?next:0}));
      if(mine!==version)return;
      results=more?[...results,...data.items]:data.items;next=data.next_offset;
      node('count').textContent=`${data.total}件 · ${data.elapsed_ms} ms`+(data.search?` · AI推論 ${data.search.inference_requests}回`:' · CPU');
      node('more').hidden=next==null;draw();notice(data.available?'':'辞書が未構築です。');
      node('plan').hidden=!data.concepts;
      node('plan-body').replaceChildren(...(data.concepts||[]).map(c=>el('p',c.label+' → '+c.terms.join(', '))));
      if(data.unmatched?.length)node('plan-body').append(el('p','現在のSource/Categoryで未照合の検索語: '+data.unmatched.slice(0,20).join(', ')));
    }catch(e){if(mine===version){notice(e.message);node('count').textContent='検索失敗';}}
    finally{node('submit').disabled=false;if(activeQuery.mode==='ai')context.runtime?.refresh();}
  }
  node('form').onsubmit=e=>{e.preventDefault();search();};
  node('mode').onchange=()=>{
    ++version;results=[];next=null;draw();node('more').hidden=true;node('plan').hidden=true;
    node('query').rows=node('mode').value==='ai'?5:2;
    node('mode-note').textContent=node('mode').value==='ai'
      ?'Bonsaiで意図・検索語を抽出し、Wiki定義と照合して選別します（通常2推論）。収録確認はローカル辞書に基づき、意味の適合はAI推定です。'
      :'通常検索は辞書の文字・別名照合です。Bonsaiを起動しません。文章の意味検索は自然言語検索を選択してください。';
    node('count').textContent='';notice('');
  };
  node('more').onclick=()=>search(true);
  node('format').onchange=draw;
  node('clear').onclick=()=>{selected.clear();draw();};
  node('copy').onclick=async()=>{try{if(text()){await copy(text());notice('選択タグをコピーしました。');}}catch(e){notice(e.message);}};
  for(const target of ['creator','chat'])node(target).onclick=()=>{if(text())insert(target,text());};
  let loaded=false;
  return {async activate(){if(loaded)return;try{
    const data=await context.api('/api/anima_prompt/dictionary/status');loaded=true;
    node('status').textContent=data.available?`利用可能 · ${data.updated_at} · `+Object.entries(data.counts).map(([s,c])=>s+': '+c.toLocaleString()).join(' / '):'辞書が未構築です。';
    node('sources').replaceChildren(...(data.sources||[]).map(source=>el('p',`${source.source} · ${source.format} · ${source.license} · ${source.url} · revision ${source.revision} · SHA256 ${source.sha256} · ${source.acquired_at}`)));
    if(data.wiki)node('sources').append(el('p',`Wiki定義 ${data.wiki.count.toLocaleString()}件 · ${data.wiki.source.license} · ${data.wiki.source.url} · revision ${data.wiki.source.revision} · SHA256 ${data.wiki.source.sha256}`));
  }catch(e){notice(e.message);}}};
}
