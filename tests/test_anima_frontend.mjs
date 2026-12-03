import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';

class Element {
  constructor(tag) { this.tagName=tag; this.children=[]; this.attributes={}; this.dataset={}; this.value=''; }
  set textContent(value) { this.children=[String(value)]; }
  get textContent() { return this.children.map(item=>typeof item==='string'?item:item.textContent).join(''); }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children=[...items]; }
  setAttribute(name,value) { this.attributes[name]=value; }
  add(option) { this.append(option); }
  focus() {}
  scrollIntoView() {}
  get lastElementChild() { return this.children.at(-1); }
  createTHead() { const node=new Element('thead');this.append(node);return node; }
  createTBody() { const node=new Element('tbody');this.append(node);return node; }
  insertRow() { const node=new Element('tr');this.append(node);return node; }
}
const descendants = node => [node,...node.children.filter(item=>typeof item!=='string').flatMap(descendants)];

test('consultation tables, individual Copy, full alternatives and selected source remain independent',async()=>{
  const previous={document:globalThis.document,Option:globalThis.Option,navigator:Object.getOwnPropertyDescriptor(globalThis,'navigator')};
  let copied;
  globalThis.document={createElement:tag=>new Element(tag)};
  globalThis.Option=class extends Element { constructor(label,value){super('option');this.textContent=label;this.value=value;} };
  Object.defineProperty(globalThis,'navigator',{configurable:true,value:{clipboard:{writeText:async text=>{copied=text;}}}});
  try {
    const sourceUrl=new URL('../features/anima_prompt/frontend/chat.js',import.meta.url);
    const source=await readFile(sourceUrl,'utf8');
    // Resolve the browser's import URLs for native Node without changing module behavior.
    const resolved=source.replace(/from (['"])([^'"]+)\1/g,(_,quote,path)=>{
      const url=path.startsWith('/')?new URL('..'+path,new URL('./',import.meta.url)):new URL(path,sourceUrl);
      return 'from '+JSON.stringify(url.href);
    });
    const {setupChat}=await import('data:text/javascript;base64,'+Buffer.from(resolved).toString('base64'));
    const fields=new Map();const field=name=>{if(!fields.has(name))fields.set(name,new Element('div'));return fields.get(name);};
    const main={positive:'1girl, white clothes, cafe',negative:'extra fingers',constraints:''};
    const options=[{prompt:{...main,positive:main.positive+', wide angle'}},{prompt:{...main,positive:main.positive+', fisheye'}}];
    const refs=['first person view\n\nShe sits across from the viewer.','fisheye\n\nThe windows curve outward.'];
    const reply='候補 | 効果\n--- | ---\npov | 対面の視点\n\n### 比較用の部分Prompt\n```text\nwindow light\n```\n<script>literal</script>';
    const message={id:2,role:'assistant',created_at:'2026-12-03 00:00:00',content:reply,
      meta:{active_prompt:main,prompt_alternatives:options,prompt_alternative:options[0].prompt,prompt_references:refs,
        prompt_reference_labels:['A','C'],
        prompt_patterns:[{name:'自然な対面',effect:'親密な視点。',tags:'first person view'},
          {name:'魚眼',effect:'直線を曲げる | 広い空間\nを強調。',tags:'fisheye'}]}};
    const chat={id:'chat-id',messages:[message],active_prompt:{...main,message_id:2}};
    const sent=[];
    const context={scope:{signal:{aborted:false}},operation:action=>action(),runtime:{refresh:()=>{}},
      api:async(path,payload)=>{
        if(path.endsWith('/send')){sent.push(payload);return {chat,meta:message.meta};}
        if(payload)return {id:'chat-id'};
        return [];
      }};
    const controller=setupChat(context,field,{default_checkpoint:'base',profiles:{base:{label:'Base'}}});
    field('chat-input').value='制作相談';
    await field('chat-form').onsubmit({preventDefault(){}});
    const nodes=descendants(field('chat-messages'));
    assert.equal(nodes.filter(node=>node.tagName==='table').length,2);
    const comparison=nodes.filter(node=>node.tagName==='table')[1];
    assert.ok(comparison.textContent.includes('C: 魚眼'));
    assert.ok(!comparison.textContent.includes('B:'));
    assert.ok(comparison.textContent.includes('直線を曲げる ／ 広い空間 を強調。'));
    assert.ok(comparison.textContent.includes('fisheye'));
    assert.equal(nodes.filter(node=>node.tagName==='script').length,0);
    const code=nodes.filter(node=>node.tagName==='code').map(node=>node.textContent);
    assert.ok(code.includes(refs[0]));assert.ok(code.includes(refs[1]));
    assert.ok(code.includes(options[1].prompt.positive));assert.ok(code.includes(main.negative));
    const partialBlock=nodes.find(node=>node.tagName==='section'&&node.textContent.includes('参考パターン C'));
    await descendants(partialBlock).find(node=>node.tagName==='button'&&node.textContent==='Copy').onclick();
    assert.equal(copied,refs[1]);
    const headings=nodes.filter(node=>node.tagName==='strong'||node.tagName==='h3').map(node=>node.textContent);
    assert.ok(headings.findIndex(text=>text.includes('参考パターン C'))<headings.indexOf('推奨案 · 完全版'));
    nodes.find(node=>node.tagName==='button'&&node.textContent==='別案 2を編集元にする').onclick();
    field('chat-input').value='この案を夕暮れに';
    await field('chat-form').onsubmit({preventDefault(){}});
    assert.equal(sent[1].source_message_id,2);assert.equal(sent[1].source_alternative,2);
    field('chat-new').onclick();assert.equal(controller.currentId(),undefined);
    assert.equal(field('chat-messages').children.length,0);
  } finally {
    globalThis.document=previous.document;globalThis.Option=previous.Option;
    if(previous.navigator)Object.defineProperty(globalThis,'navigator',previous.navigator);else delete globalThis.navigator;
  }
});
