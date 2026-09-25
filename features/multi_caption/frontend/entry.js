import {defineFeature} from '/frontend/shell/lifecycle.js';
import {jobClient} from '/frontend/shared/job-client.js';
import {uploadSource} from '/frontend/shared/files.js';
import {copy} from '/frontend/shared/clipboard.js';
import {createService} from './service.js';

export const {mount,unmount,canLeave,saveDraft}=defineFeature(async context=>{
  const $=id=>context.root.querySelector('#mc-'+id),service=createService(context.api);
  const node=(tag,text='')=>{const element=document.createElement(tag);element.textContent=text;return element;};
  const say=text=>$('notice').textContent=text;
  let source=null,session=null,activeJob=null,pending=false,offset=0,next=null,assetOffset=0,lastBonsai;
  const labels={pony:'Pony / Danbooru tags',sdxl:'SDXL prompt',flux:'FLUX prompt',krea2:'Krea2 prompt',generic:'Generic caption',negative:'Negative candidates (SDXL / Pony)',avoid:'Avoid instructions (FLUX / Krea2)',recommended_caption:'Recommended Caption',recommended_prompt:'Recommended Prompt'};
  for(const [key,label] of Object.entries(labels)){
    const card=node('section');card.className='utility-card';const field=node('label',label),input=node('textarea');input.id='mc-output-'+key;input.maxLength=40000;field.append(input);
    const button=node('button','Copy');button.onclick=()=>copy(input.value).then(()=>say('Copied')).catch(e=>say(e.message));card.append(field,button);$('outputs').append(card);
  }
  async function task(fn){try{await context.operation(fn);}catch(error){if(error.name!=='AbortError')say(error.message);}}
  function showSource(value){source=value;$('source-name').textContent=value?.filename||'';$('preview').hidden=!value;if(value)$('preview').src=value.url||'/api/multi_caption/asset/'+value.id;}
  function controls(){for(const id of ['run-all','run-selected'])$(id).disabled=pending;$('cancel').disabled=!pending;}
  async function engines(){
    const current=new Map([...$('engines').querySelectorAll('input')].map(i=>[i.value,i.checked]));
    const data=await service.action({action:'engines'});$('engines').replaceChildren();
    for(const engine of data.engines){const label=node('label');label.className='mc-engine';const check=node('input');check.type='checkbox';check.value=engine.id;check.id='mc-engine-'+engine.id;check.disabled=engine.status!=='AVAILABLE';check.checked=!check.disabled&&(current.get(engine.id)??engine.id==='wd14');label.append(check,document.createTextNode(' '+engine.name+' · '+engine.status+' · '+engine.resource),node('small',engine.reason));$('engines').append(label);}
  }
  async function assets(){const rows=await service.action({action:'assets',limit:25,offset:assetOffset});$('assets').replaceChildren(new Option('Select Asset',''));for(const item of rows.filter(r=>['image/png','image/jpeg','image/webp'].includes(r.mime)))$('assets').append(new Option(item.source+' · '+item.relative_path,item.id));$('assets-prev').disabled=assetOffset===0;$('assets-next').disabled=rows.length<25;}
  function comparison(rows){
    $('results').replaceChildren();
    for(const r of rows){const card=node('article');card.append(node('h4',r.engine+' · '+r.status),node('p',r.error||((r.duration??0).toFixed(1)+' s')));
      if(r.raw_asset_id){const link=node('a','Full raw JSON / all scores');link.href='/api/multi_caption/asset/'+r.raw_asset_id;link.target='_blank';link.rel='noopener';card.append(link);}
      if(r.engine==='wd14'&&r.raw.selected){
        const tags=Object.entries(r.raw.selected).map(([category,items])=>category+': '+items.map(t=>t.tag+' ('+t.confidence.toFixed(3)+')').join(', ')).join('\n');card.append(node('h5','Thresholded tags'),node('pre',tags));const button=node('button','Copy thresholded tags');button.onclick=()=>copy(tags).catch(e=>say(e.message));card.append(button,node('h5','Raw scores (top 100; all scores in JSON)'));
        const raw=node('pre',[...r.raw.scores].sort((a,b)=>b.confidence-a.confidence).slice(0,100).map(t=>`${t.tag}\t${t.category}\t${t.confidence.toFixed(4)}`).join('\n'));card.append(raw);
      }else card.append(node('pre',JSON.stringify(r.raw,null,2)));
      $('results').append(card);
    }
  }
  function display(record){
    session=record;showSource({id:record.source_asset_id,filename:record.filename,url:'/api/multi_caption/asset/'+record.preview_asset_id});comparison(record.engines);
    for(const key of Object.keys(labels))$('output-'+key).value=record.outputs[key]||'';
    $('structured').value=JSON.stringify(record.normalized,null,2);$('conflicts').textContent=(record.normalized.conflicts||[]).join('\n');
    $('title').value=record.filename;$('notes').value=record.notes;$('tags').value=record.tags.join(', ');$('character-id').value=record.character_id;$('workflow-id').value=record.workflow_id;
    $('saved-links').replaceChildren();for(const link of record.saved){const b=node('button','Open '+link.variant+' in Prompt Library');b.onclick=()=>context.navigate('prompt_library',link.prompt_id);$('saved-links').append(b);}
  }
  function edits(){if(!session)throw Error('Run an engine or open a session first');return {id:session.id,version:session.version,outputs:Object.fromEntries(Object.keys(labels).map(k=>[k,$('output-'+k).value])),notes:$('notes').value,tags:$('tags').value.split(',').map(s=>s.trim()).filter(Boolean),character_id:$('character-id').value,workflow_id:$('workflow-id').value,title:$('title').value};}
  async function history(){const page=await service.action({action:'search',query:$('query').value,limit:15,offset});next=page.next_offset;$('history').replaceChildren();for(const row of page.items){const card=node('article'),button=node('button',row.title);button.onclick=()=>context.navigate('multi_caption',row.record_id);card.append(button,node('p',`${row.metadata.status} · ${new Date(row.metadata.created*1000).toLocaleString()} · ${row.metadata.engines.join(', ')} · Saved ${row.metadata.saved_prompt_count}`),node('p',row.snippet));$('history').append(card);}$('prev').disabled=offset===0;$('next').disabled=next==null;}
  async function open(id){display(await service.action({action:'get',id}));say('Session '+id+' · '+session.status);}
  const jobs=jobClient(context,'multi_caption',job=>{
    activeJob=job.id||activeJob;pending=['queued','running','cancel_requested'].includes(job.status);controls();say(job.status+' · '+(job.error||(job.message?.startsWith('{')?'Engine processing':job.message)||''));
    if(['cancelled','interrupted','failed'].includes(job.status)&&job.id)task(async()=>{try{await open(job.id);}catch{}await history();});
  },async(result)=>{pending=false;controls();await open(result.run_id);context.adoptRecord(result.run_id);await history();});
  async function run(mode){if(pending)return;if(!source)throw Error('Select an image first');const selected=[...$('engines').querySelectorAll('input:checked:not(:disabled)')].map(i=>i.value);const job=await jobs.submit('multi_caption_run',{mode,engines:selected,source_asset_id:source.id,filename:source.filename,general_threshold:Number($('general').value),character_threshold:Number($('character-threshold').value)});activeJob=job.id;pending=true;context.adoptRecord(null);controls();say('Job submitted. You may navigate away.');}
  async function upload(file){showSource(await uploadSource(file,body=>service.action({action:'upload',...body}),context.signal));session=null;say('Image ready');}
  $('upload').onchange=e=>task(()=>upload(e.target.files[0]));$('drop').ondragover=e=>e.preventDefault();$('drop').ondrop=e=>{e.preventDefault();task(()=>upload(e.dataTransfer.files[0]));};
  $('assets').onchange=()=>task(async()=>{if($('assets').value){showSource(await service.action({action:'source',id:$('assets').value}));session=null;say('Asset selected');}});
  $('assets-prev').onclick=()=>task(async()=>{assetOffset=Math.max(0,assetOffset-25);await assets();});$('assets-next').onclick=()=>task(async()=>{assetOffset+=25;await assets();});
  $('run-all').onclick=()=>task(()=>run('all'));$('run-selected').onclick=()=>task(()=>run('selected'));$('cancel').onclick=()=>task(async()=>{await service.cancel(activeJob);say('Cancellation requested');});
  $('check-engines').onclick=()=>task(engines);$('copy-json').onclick=()=>task(()=>copy($('structured').value));
  $('save-session').onclick=()=>task(async()=>{const value=edits();session=await service.action({action:'save',...value});say('Latest edits saved');await history();});
  $('remerge').onclick=()=>task(async()=>{display(await service.action({action:'remerge',...edits()}));say('Outputs rebuilt from saved raw results');});
  async function savePrompts(variants){const result=await service.action({action:'prompts',...edits(),variants});session=result.session;const title=$('title').value;display(session);$('title').value=title;say(result.saved.length+' Prompt(s) saved with current edits and reference image');await history();}
  $('save-prompt').onclick=()=>task(()=>savePrompts([$('variant').value]));$('save-all').onclick=()=>task(()=>savePrompts(['pony','sdxl','flux','krea2','generic']));
  $('history-form').onsubmit=e=>{e.preventDefault();offset=0;task(history);};$('prev').onclick=()=>task(async()=>{offset=Math.max(0,offset-15);await history();});$('next').onclick=()=>task(async()=>{offset=next;await history();});
  await Promise.all([engines(),assets(),history()]);
  if(context.recordId&&!context.saved)await open(context.recordId);
  // Explicit history navigation takes precedence over a previously delivered Job.
  if(!context.recordId||context.saved)jobs.resume();
  return {snapshot:()=>({source,session,activeJob,pending}),restore:state=>{activeJob=state.activeJob;pending=state.pending;if(state.session)display(state.session);else showSource(state.source);controls();},runtime:state=>{if(lastBonsai!==state.bonsai){lastBonsai=state.bonsai;engines().catch(e=>say(e.message));}}};
});
