import {defineFeature} from '/frontend/shell/lifecycle.js';
import {createService} from './service.js';
export const {mount,unmount,canLeave,saveDraft}=defineFeature(async context=>{
 const {root,scope}=context,service=createService(context.api),$=id=>root.querySelector('#'+id);
 let selected=context.recordId,busy=false;
 const text=(tag,value)=>{const e=document.createElement(tag);e.textContent=value;return e};
 async function detail(id){selected=id;const job=await service.get(id);if(context.signal.aborted)return;const box=$('job-detail');box.replaceChildren(text('h3',job.feature_id+' / '+job.operation_id+' · '+job.status),text('p',job.id));
  if(['queued','running','cancel_requested'].includes(job.status)){const button=text('button',job.status==='cancel_requested'?'Cancel requested':'Cancel Job');button.disabled=job.status==='cancel_requested';button.onclick=async()=>{await service.cancel(id);await detail(id);};box.append(button);}
  box.append(text('p','Created: '+new Date(job.created_at*1000).toLocaleString()+' · Finished: '+(job.finished_at?new Date(job.finished_at*1000).toLocaleString():'—')));
  for(const output of job.outputs){const link=text('a',output.role+' · '+output.asset_id);link.href='/api/v1/jobs/'+job.id+'/outputs/'+output.asset_id;link.download=output.asset_id;box.append(link,text('br',''));}
  box.append(text('h4','Result / Error'),text('pre',JSON.stringify(job.result,null,2)),text('p',job.error||''),text('h4','Events'));
  for(const event of job.events)box.append(text('p',new Date(event.created_at*1000).toLocaleTimeString()+' · '+event.event+' · '+event.message));
  box.append(text('h4','Telemetry'),text('pre',JSON.stringify(job.telemetry,null,2)));
 }
 async function refresh(){if(busy)return;busy=true;try{const jobs=await service.list($('job-filter').value);if(context.signal.aborted)return;$('job-list').replaceChildren();
  for(const job of jobs){const card=document.createElement('article');const button=text('button',job.feature_id+' / '+job.operation_id+' · '+job.status);button.onclick=()=>detail(job.id);card.append(button,text('p',`Started: ${job.started_at?new Date(job.started_at*1000).toLocaleString():'—'} · Progress: ${job.progress==null?'indeterminate':Math.round(job.progress)+'%'} · ${job.resource.lane}`),text('p',job.message));if(job.error)card.append(text('p',job.error));$('job-list').append(card);}
  $('job-message').textContent=jobs.length+' jobs';if(selected)await detail(selected);
 }catch(error){if(error.name!=='AbortError')$('job-message').textContent=error.message;}finally{busy=false;}}
 $('job-filter').onchange=refresh;$('job-refresh').onclick=refresh;
 async function poll(){await refresh();if(!context.signal.aborted)scope.timeout(poll,2000);}await poll();
 return {snapshot:()=>({selected}),restore:s=>{selected=s.selected;}};
});
