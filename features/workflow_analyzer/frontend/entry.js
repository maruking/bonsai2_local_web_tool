import {defineFeature} from '/frontend/shell/lifecycle.js';
import {jobClient} from '/frontend/shared/job-client.js';
import {copy} from '/frontend/shared/clipboard.js';
import {createService} from './service.js';
export const {mount,unmount,canLeave,saveDraft}=defineFeature(async context=>{
 const $=id=>context.root.querySelector('#wa-'+id),service=createService(context.api);
 const node=(tag,text='')=>{const el=document.createElement(tag);el.textContent=text;return el;};
 const say=text=>$('notice').textContent=text;
 let workflowId=context.recordId||'',analysis=null,offset=0,next=null,historyOffset=0,activeJob=null,pending=false;
 const task=fn=>context.operation(fn).catch(e=>{if(e.name!=='AbortError')say(e.message);});
 function controls(){for(const id of ['explain','ask'])$(id).disabled=pending||!analysis||analysis.freshness!=='CURRENT';$('cancel').disabled=!pending;}
 async function search(){const page=await service.action({action:'workflows',query:$('query').value,limit:25,offset});next=page.next_offset;$('workflows').replaceChildren(new Option('Select Workflow',''));for(const r of page.items)$('workflows').append(new Option(r.title+' · '+r.metadata.status,r.record_id));$('workflows').value=workflowId;$('prev').disabled=!offset;$('next').disabled=next==null;}
 async function history(){if(!workflowId)return;const rows=await service.action({action:'history',workflow_id:workflowId,offset:historyOffset});$('history').replaceChildren();for(const r of rows.slice(0,20)){const b=node('button',new Date(r.created*1000).toLocaleString()+' · '+r.freshness);b.onclick=()=>task(()=>open(r.id));$('history').append(b);}$('hprev').disabled=!historyOffset;$('hnext').disabled=rows.length<21;return rows;}
 function parameter(){const p=analysis?.package.parameters.find(p=>p.id===$('parameter').value);if(!p)return;const saved=analysis.parameter_notes.find(n=>n.parameter_id===p.id);$('guide').textContent=`${p.context} · Current: ${p.current==null?'Unknown':p.current} · ${p.impact} · General guidance: ${p.general_guidance}`;$('suggested').value=saved?.suggested||'';$('note').value=saved?.note||'';}
 function display(record){analysis=record;const p=record.package;workflowId=p.workflow_id;$('workflow').textContent=`${p.name} · ${p.type} · ${p.path} · ${record.freshness||'CURRENT'} · SHA256 ${record.workflow_hash}`;$('summary').textContent=`用途分類（Parser推定）: ${p.type} / ${p.category||'未分類'} · Nodes ${p.node_count} · Links ${p.link_count}`;
  $('flow').replaceChildren(...p.flow.map((layer,i)=>node('p',(i+1)+'. '+layer.map(n=>n.type+' #'+n.id+' ['+n.group+']').join(' / '))));
  $('groups').replaceChildren(...Object.entries(p.node_groups).map(([g,ids])=>node('p',g+': '+ids.map(id=>{const n=p.nodes.find(n=>n.id===id);return n.type+' #'+id;}).join(', '))));
  $('custom').textContent=JSON.stringify(p.custom_nodes,null,2);$('package').textContent=JSON.stringify(p,null,2);
  $('issues').replaceChildren(...p.issues.map(i=>node('p',`${i.severity} · ${i.code} · ${i.message} · ${i.node_ids.join(', ')}`)));if(!p.issues.length)$('issues').append(node('p','検出なし（完全な実行妥当性の保証ではありません）'));
  $('cost').replaceChildren(...p.cost_hints.map(x=>node('p',x)));
  $('models').replaceChildren(...p.model_availability.map(m=>node('p',`${m.name} · ${m.type} · ${m.status} · ${Object.entries(m.storages).map(([k,v])=>k+': '+v).join(' / ')} · ${m.match_type}`)));
  $('parameter').replaceChildren(...p.parameters.map(v=>new Option(`${v.node_type} #${v.node_id} · ${v.name} · Current: ${v.current==null?'Unknown':String(v.current).slice(0,150)} · ${v.impact}`,v.id)));parameter();
  $('explanations').replaceChildren();for(const e of record.explanations){const card=node('article');card.append(node('h4',e.question||'A–J 解説'),node('small',`${e.model} · ${new Date(e.created*1000).toLocaleString()} · AI生成／内容を確認してください`),node('pre',e.explanation));$('explanations').append(card);}
  $('experiments').replaceChildren();for(const e of p.experiments){const card=node('article'),button=node('button','Use suggestion · '+e.parameter_id);button.onclick=()=>{$('parameter').value=e.parameter_id;parameter();$('suggested').value=String(e.suggested);$('note').value=e.reason;};card.append(node('p',`#${e.node_id} ${e.parameter}: ${e.current} → ${e.suggested}`),node('p',e.reason),button);$('experiments').append(card);}controls();
 }
 async function open(id){display(await service.action({action:'get',id}));say(analysis.freshness+' · saved analysis');}
 async function select(id){workflowId=id;analysis=null;historyOffset=0;context.adoptRecord(id);controls();const rows=await history();if(rows?.length)await open(rows[0].id);else{$('workflow').textContent=id+' · Analyze Structureで解析を開始';say('未解析。Analyze Structureを押してください。');}}
 const jobs=jobClient(context,'workflow_analyzer',j=>{activeJob=j.id||activeJob;pending=['queued','running','cancel_requested'].includes(j.status);controls();say(j.status+' · '+(j.error||j.message||''));},async result=>{pending=false;if(result.workflow_id===workflowId){await open(result.analysis_id);await history();}else say('別途実行したWorkflowの解析が完了しました。対象の履歴から開けます。');controls();});
 async function explain(question=''){if(!analysis)throw Error('Analyze Structure first');const j=await jobs.submit('explain_workflow',{analysis_id:analysis.id,question});activeJob=j.id;pending=true;controls();}
 $('search-form').onsubmit=e=>{e.preventDefault();offset=0;task(search);};$('prev').onclick=()=>task(async()=>{offset=Math.max(0,offset-25);await search();});$('next').onclick=()=>task(async()=>{offset=next;await search();});
 $('workflows').onchange=()=>{if($('workflows').value)context.navigate('workflow_analyzer',$('workflows').value);};
 $('analyze').onclick=()=>task(async()=>{if(!workflowId)throw Error('Select Workflow first');const r=await service.action({action:'analyze',workflow_id:workflowId});await open(r.id);await history();say('Structure saved · CPU only');});
 $('library').onclick=()=>{if(workflowId)context.navigate('workflow_library',workflowId);};$('parameter').onchange=parameter;
 $('save-note').onclick=()=>task(async()=>{if(!analysis)throw Error('Select analysis first');const key=$('parameter').value;display(await service.action({action:'note',analysis_id:analysis.id,parameter_id:key,note:$('note').value,suggested:$('suggested').value}));$('parameter').value=key;parameter();say('Parameter note saved');});
 $('copy').onclick=()=>task(async()=>{const p=analysis?.package.parameters.find(p=>p.id===$('parameter').value);if(!p)throw Error('Select parameter first');await copy(`Workflow: ${analysis.package.name}\nAnalysis: ${analysis.id} / ${analysis.freshness}\nSHA256: ${analysis.workflow_hash}\nTarget Node: ${p.node_type} #${p.node_id}\nParameter: ${p.name}\nCurrent: ${p.current==null?'Unknown':p.current}\nSuggested: ${$('suggested').value||'未指定'}\nReason: ${$('note').value||p.general_guidance}\nSuggestion only / 手動比較 / JSON変更なし`);say('Change Plan copied');});
 $('explain').onclick=()=>task(()=>explain());$('ask').onclick=()=>task(async()=>{if(!$('question').value.trim())throw Error('質問を入力してください');await explain($('question').value);});$('cancel').onclick=()=>task(()=>service.cancel(activeJob));
 $('fresh').onclick=()=>task(async()=>{if(analysis)await open(analysis.id);await history();});$('hprev').onclick=()=>task(async()=>{historyOffset=Math.max(0,historyOffset-20);await history();});$('hnext').onclick=()=>task(async()=>{historyOffset+=20;await history();});
 await search();if(workflowId&&!context.saved)await select(workflowId);controls();jobs.resume();
 return {snapshot:()=>({workflowId,analysis,activeJob,pending}),restore:async s=>{workflowId=s.workflowId;activeJob=s.activeJob;pending=s.pending;if(s.analysis)await open(s.analysis.id);await history();controls();}};
});
