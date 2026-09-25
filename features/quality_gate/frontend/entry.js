import {defineFeature} from '/frontend/shell/lifecycle.js';
import {copy} from '/frontend/shared/clipboard.js';
import {createService} from './service.js';

export const {mount,unmount,canLeave,saveDraft}=defineFeature(async context=>{
  const $=id=>context.root.querySelector('#qg-'+id), service=createService(context.api);
  const node=(tag,text='')=>{const el=document.createElement(tag);el.textContent=text;return el;};
  const say=text=>$('notice').textContent=text;
  const task=fn=>context.operation(fn).catch(e=>{if(e.name!=='AbortError')say(e.message);});
  let run=null, source=null, offset=0, next=null, sourceOffset=0, sourceNext=null;
  const input=()=>({source_qa_id:$('source-id').value.trim(),preset:$('preset').value,dialect:$('dialect').value});
  function sourceView(qa){
    source=qa;$('source-id').value=qa.id;$('preview').hidden=!qa.preview_asset_id;
    if(qa.preview_asset_id)$('preview').src='/api/generation_qa/asset/'+qa.preview_asset_id;
    const c=qa.context||{};
    $('source-summary').replaceChildren(node('p',`${qa.filename} · ${qa.mode} · QA ${qa.decision} · v${qa.version}`),
      node('p',`Character: ${c.character?.name||'—'} / Prompt: ${c.prompt?.title||'—'} v${c.prompt?.version||'—'}`),
      node('p',`Model: ${c.model?.filename||c.prompt?.model_type||'—'} / Workflow: ${c.workflow?.name||'—'}`));
    const metrics=node('details');metrics.append(node('summary','保存済みTechnical metrics'),node('pre',JSON.stringify(qa.metrics,null,2)));$('source-summary').append(metrics);
    if(c.character)$('source-summary').append(node('p','LOCK: '+(c.character.locks||[]).map(a=>`${a.name}: ${a.value}`).join(' / ')),node('p','VARIABLE（対象外）: '+(c.character.variables||[]).map(a=>a.name).join(' / ')));
  }
  function issueView(issues){$('issues').replaceChildren();for(const i of issues){const card=node('article');card.append(node('h4',`${i.category} · ${i.effective_severity||i.override_severity||i.severity} · ${i.source}`),node('p',i.observation),node('p',`${i.id} · ${i.status} · Trust ${i.trust||'—'} · Action ${i.gate_action||'—'} · Confidence ${i.confidence??'Unknown'}`));$('issues').append(card);}}
  function clearGate(){run=null;for(const id of ['state','decision','reasons','blocking','review','eligibility','manual','excluded','conditions','guidance','candidates','package'])$(id).replaceChildren();$('negative').value='';$('avoid').value='';$('override').value='AUTO';$('notes').value='';$('save').disabled=true;$('copy-package').disabled=true;}
  async function loadSource(id){clearGate();sourceView(await service.action({action:'source',id}));issueView(source.issues);const dialect=String(source.context?.prompt?.model_type||'generic').toLowerCase();$('dialect').value=[...$('dialect').options].some(o=>o.value===dialect)?dialect:'generic';context.adoptRecord('qa-'+id);say('保存済みQAを読み込みました。Generate Gate Previewで判定します。');}
  function display(item){
    run=item;sourceView(item.qa);const p=item.package;$('preset').value=p.preset;$('dialect').value=p.dialect;
    $('state').textContent=`${item.id?'Saved Gate':'Unsaved preview'} · QA ${item.source_state} / Rules ${item.rule_state}`;
    $('decision').textContent=`${p.decision} · ${p.decision_source} / rule candidate ${p.rule_candidate}`;
    $('reasons').replaceChildren(...p.reasons.map(r=>node('p',r)));
    $('blocking').textContent='Blocking Issues: '+(p.blocking_issues.join(', ')||'なし')+(p.decision==='BLOCK'?' · 最終Decision BLOCKにより下流へ渡さない':'');
    $('review').textContent='Review Issues: '+(p.review_issues.join(', ')||'なし');
    $('eligibility').textContent=`Retry eligible: ${p.retry_eligible} · Downstream allowed: ${p.downstream_allowed} · 自動実行なし`;
    $('manual').replaceChildren(...p.manual_review_notes.map(t=>node('p',t)));issueView(p.evaluated_issues);
    $('excluded').replaceChildren(...[...p.dismissed_issues,...p.excluded_issues].map(i=>node('p',`${i.id} · ${i.category} · ${i.status} · ${i.exclusion_reason||'Dismissed — 判定・候補から除外'}`)));
    $('negative').value=p.negative_prompt;$('avoid').value=p.avoid_instructions.join('\n');
    $('candidates').replaceChildren(...[...p.negative_candidates,...p.avoid_candidates].map(c=>node('p',`${c.text} ← Issue ${c.source_issue_id} / ${c.category} / ${c.severity} / ${c.source}: ${c.reason}`)));
    $('conditions').replaceChildren();for(const c of p.retry_conditions){const d=node('details');d.append(node('summary',`${c.type} · ${c.field_name||c.metric||'Prompt'} · ${c.verification} · retry eligible ${c.retry_eligible}`),node('pre',JSON.stringify(c,null,2)));$('conditions').append(d);}if(!p.retry_conditions.length)$('conditions').append(node('p','明示可能な条件はありません。'));
    $('guidance').replaceChildren(...p.regeneration_guidance.map(g=>{const a=node('article');a.append(node('h4',`Priority ${g.priority} · ${g.category}`),node('p',g.text),node('p',`Issue ${g.source_issue_id}: ${g.reason}`));return a;}));
    $('override').value=item.user_decision||'AUTO';$('notes').value=item.notes||'';$('package').textContent=JSON.stringify(p,null,2);$('save').disabled=false;$('copy-package').disabled=!item.id;
  }
  async function open(id){display(await service.action({action:'get',id}));say('保存済みGateを読み込みました。');}
  async function sources(){const p=await service.action({action:'sources',query:$('source-query').value,limit:15,offset:sourceOffset});sourceNext=p.next_offset;$('sources').replaceChildren(new Option('Select saved QA',''));for(const r of p.items)$('sources').append(new Option(`${r.title} · ${r.metadata.decision} · ${r.record_id}`,r.record_id));$('sprev').disabled=!sourceOffset;$('snext').disabled=sourceNext==null;}
  async function history(){const p=await service.action({action:'search',query:$('query').value,limit:15,offset});next=p.next_offset;$('history').replaceChildren();for(const r of p.items){const m=r.metadata,a=node('article'),img=node('img'),b=node('button',r.title+' · Gate '+m.decision);if(m.preview_asset_id)img.src='/api/generation_qa/asset/'+m.preview_asset_id;img.alt='QA thumbnail';b.onclick=()=>context.navigate('quality_gate',r.record_id);a.append(img,b,node('p',`${new Date(m.created*1000).toLocaleString()} · QA ${m.qa_decision} · HIGH ${m.high_count} / MEDIUM ${m.medium_count} · ${m.character} · ${m.model} · ${m.workflow}`));$('history').append(a);}$('prev').disabled=!offset;$('next').disabled=next==null;}
  $('sources').onchange=()=>{if($('sources').value)task(()=>loadSource($('sources').value));};$('load').onclick=()=>task(()=>loadSource($('source-id').value.trim()));
  $('source-form').onsubmit=e=>{e.preventDefault();sourceOffset=0;task(sources);};$('sprev').onclick=()=>task(async()=>{sourceOffset=Math.max(0,sourceOffset-15);await sources();});$('snext').onclick=()=>task(async()=>{sourceOffset=sourceNext;await sources();});
  $('generate').onclick=()=>task(async()=>{const item=await service.action({action:'preview',...input()});display(item);context.adoptRecord('qa-'+item.source_qa_id);say('Previewを作成しました。内容を確認してSave Gate。');});
  $('open-qa').onclick=()=>{if(source)context.navigate('generation_qa',source.id);};
  for(const id of ['preset','dialect','source-id'])$(id).onchange=()=>{if(run){$('save').disabled=true;say('入力を変更しました。Generate Gate Previewで再判定してください。');}};
  $('save').onclick=()=>task(async()=>{const edits={user_decision:$('override').value,notes:$('notes').value};const body=run.id?{action:'save',id:run.id,version:run.version,...edits}:{action:'create',source_qa_id:run.source_qa_id,preset:run.package.preset,dialect:run.package.dialect,source_hash:run.source_hash,rule_hash:run.rule_hash,...edits};display(await service.action(body));context.adoptRecord(run.id);await history();say('Gateを保存しました。原QA・Promptは変更していません。');});
  $('copy-negative').onclick=()=>task(async()=>{await copy($('negative').value);say('Negative候補をコピーしました。');});$('copy-avoid').onclick=()=>task(async()=>{await copy($('avoid').value);say('Avoid候補をコピーしました。');});
  $('copy-package').onclick=()=>task(async()=>{if($('override').value!==(run.user_decision||'AUTO')||$('notes').value!==run.notes)throw Error('変更をSave GateしてからCopyしてください。');display(await service.action({action:'get',id:run.id}));await copy(JSON.stringify(run.package,null,2));say('保存済みGate Packageをコピーしました（最新STALE状態を確認済み）。');});
  $('history-form').onsubmit=e=>{e.preventDefault();offset=0;task(history);};$('prev').onclick=()=>task(async()=>{offset=Math.max(0,offset-15);await history();});$('next').onclick=()=>task(async()=>{offset=next;await history();});
  const settings=await service.action({action:'settings'});for(const [id,p] of Object.entries(settings.presets))$('preset').append(new Option(p.label,id));for(const d of settings.dialects)$('dialect').append(new Option(d.toUpperCase(),d));$('dialect').value='generic';
  await Promise.all([sources(),history()]);if(context.recordId?.startsWith('qa-'))await loadSource(context.recordId.slice(3));else if(context.recordId)await open(context.recordId);
  return {snapshot:()=>({run,source}),restore:async saved=>{if(saved.run?.id)await open(saved.run.id);else if(saved.run)display(saved.run);else if(saved.source)await loadSource(saved.source.id);}};
});
