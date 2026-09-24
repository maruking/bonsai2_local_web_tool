import {defineFeature} from '/frontend/shell/lifecycle.js';
import {createService} from './service.js';
import {jobClient} from '/frontend/shared/job-client.js';
export const {mount,unmount,canLeave,saveDraft}=defineFeature(async context=>{
 const $=id=>context.root.querySelector('#'+id),service=createService(context.api);
 let offset=0,sourceOffset=0,nextOffset=null,items=[],lastAnswer=null;
 const text=(tag,value)=>{const n=document.createElement(tag);n.textContent=value;return n;};
 const say=s=>$('rag-notice').textContent=s;
 const filters=()=>({collection:$('collection').value,source_type:$('source-type').value,date_from:$('from').value,date_to:$('to').value});
 async function showChunk(id){try{const c=await service.action({action:'chunk',id});$('source-detail').replaceChildren(text('h3',c.title+' — '+c.filename),text('p',c.heading+' · '+c.status),text('pre',c.text));}catch(e){say(e.message);}}
 async function showSource(id,page=0){const r=await service.action({action:'source',id,offset:page});$('source-detail').replaceChildren(text('h3',r.source.title+' — '+r.source.filename),text('p',r.source.status));for(const c of r.chunks){$('source-detail').append(text('h4',c.heading),text('pre',c.text));}if(r.next_offset!=null){const b=text('button','Next chunks');b.onclick=()=>showSource(id,r.next_offset);$('source-detail').append(b);}}
 function render(){$('previous').disabled=offset===0;$('next').disabled=nextOffset==null;const filter=$('local-filter').value.toLocaleLowerCase();$('rag-results').replaceChildren();for(const r of items){if(filter&&!(r.title+' '+r.snippet).toLocaleLowerCase().includes(filter))continue;const card=text('article',''),button=text('button',r.title+' — '+r.metadata.heading);button.onclick=()=>showChunk(r.record_id);card.append(button,text('p',r.snippet),text('small',r.metadata.filename+' · '+r.source_type+' · '+r.score_type));$('rag-results').append(card);}}
 async function search(){const r=await service.action({action:'search',query:$('rag-query').value,filters:filters(),limit:25,offset});items=r.items;nextOffset=r.next_offset;render();$('previous').disabled=offset===0;$('next').disabled=nextOffset==null;say(items.length+' results');}
 async function refresh(){const s=await service.action({action:'status'});$('rag-status').textContent=`Sources ${s.sources} · Indexed Files ${s.indexed_files} · Chunks ${s.chunks} · Missing ${s.counts.missing||0} · Failed ${s.counts.failed||0} · Changed ${s.last_refresh.changed||0} · Last Refresh ${s.last_refresh.finished_at?new Date(s.last_refresh.finished_at*1000).toLocaleString():'—'} · ${s.provider} · Embedding: ${s.embedding_status}`;const list=await service.action({action:'sources',offset:sourceOffset});$('source-list').replaceChildren();for(const source of list.items){const b=text('button',source.title+' · '+source.collection+' · '+source.status+(source.duplicates>1?' · Duplicate':''));b.onclick=()=>showSource(source.id);$('source-list').append(b);}$('sources-prev').disabled=sourceOffset===0;$('sources-next').disabled=list.next_offset==null;}
 const jobs=jobClient(context,'chat_archive_rag',job=>say(job.status+' · '+(job.error||job.message||'')),async(result,meta)=>{
  if(meta.kind==='index'){await refresh();say('Index refresh complete');return;}
  lastAnswer=result;renderAnswer(result);
 });
 function renderAnswer(result){
  $('rag-answer').replaceChildren(text('h3','Answer'),text('pre',result.answer),text('h4','Sources'));
  for(const source of result.sources){const b=text('button',`[${source.number}] ${source.title} — ${source.filename} — ${source.heading}`);b.onclick=()=>{$('source-detail').replaceChildren(text('h3',source.title),text('p','回答時点の引用内容'+(source.excerpted?'（抜粋）':'')),text('pre',source.text));};$('rag-answer').append(b);}
 }
 async function submit(operation,body,meta){await context.operation(()=>jobs.submit(operation,body,meta));}
 $('rag-form').onsubmit=e=>{e.preventDefault();offset=0;search().catch(e=>say(e.message));};$('local-filter').oninput=render;
 $('previous').onclick=()=>{offset=Math.max(0,offset-25);search()};$('next').onclick=()=>{offset=nextOffset;search()};
 $('sources-prev').onclick=()=>{sourceOffset=Math.max(0,sourceOffset-25);refresh()};$('sources-next').onclick=()=>{sourceOffset+=25;refresh()};
 $('refresh-index').onclick=()=>submit('rag_index',{}, {kind:'index'}).catch(e=>say(e.message));
 $('rebuild-index').onclick=()=>submit('rag_index',{rebuild:true},{kind:'index'}).catch(e=>say(e.message));
 $('ask-archive').onclick=()=>submit('ask_archive',{query:$('rag-query').value,filters:filters()},{kind:'ask'}).catch(e=>say(e.message));
 $('save-settings').onclick=async()=>{try{const folders=$('folders').value.split('\n').filter(x=>x.trim()).map(line=>{const [id,collection,...parts]=line.split('|').map(x=>x.trim());return {id,collection,path:parts.join('|')}});await service.action({action:'settings',folders});say('保存しました。Refresh Indexで反映します。');}catch(e){say(e.message);}};
 const cfg=await service.action({action:'settings'});$('folders').value=cfg.folders.map(f=>f.id+' | '+f.collection+' | '+f.path).join('\n');await refresh();jobs.resume();
 const opened=await service.action({action:'open'});
 async function observeRefresh(){try{const job=await service.job(opened.job_id);if(['queued','running','cancel_requested'].includes(job.status))context.scope.timeout(observeRefresh,2000);else await refresh();}catch(e){if(e.name!=='AbortError')say(e.message);}}
 if(opened.job_id)context.scope.timeout(observeRefresh,1000);
 if(context.recordId)await showChunk(context.recordId);
 return {snapshot:()=>({items,offset,nextOffset,lastAnswer}),restore:s=>{items=s.items;offset=s.offset;nextOffset=s.nextOffset??null;lastAnswer=s.lastAnswer;if(lastAnswer)renderAnswer(lastAnswer);render()},afterRestore:render};
});
