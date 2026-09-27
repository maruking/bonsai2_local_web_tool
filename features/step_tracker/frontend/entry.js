import {defineFeature} from '/frontend/shell/lifecycle.js';
import {createService} from './service.js';

export const {mount,unmount,canLeave,saveDraft}=defineFeature(async context=>{
 const $=id=>context.root.querySelector('#st-'+id),api=createService(context.api).action;
 const el=(tag,value='')=>{const node=document.createElement(tag);node.textContent=value;return node;};
 const fmt=value=>value==null?'—':typeof value==='string'?value:JSON.stringify(value,null,2);
 const notice=value=>$('notice').textContent=value;
 const task=fn=>context.operation(fn).catch(error=>{if(error.name!=='AbortError')notice(error.message);});
 let projects=[],rows=[],selected=null,syncEntries=[],importDraft=null;
 const savedProject=new URLSearchParams(location.hash.split('?')[1]||'').get('project');
 function projectId(){return $('project').value;}
 function remember(id){const query=new URLSearchParams({project:id});history.replaceState(null,'','#/step-tracker?'+query);}
 function badge(status){const span=el('span',status);span.className='st-badge st-'+status;return span;}
 async function refreshProjects(prefer){const data=await api({action:'projects'});projects=data.projects;const selector=$('project'),choice=prefer||selector.value||savedProject;selector.replaceChildren();for(const project of projects){const option=el('option',project.name);option.value=project.project_id;selector.append(option);}if(projects.some(p=>p.project_id===choice))selector.value=choice;await refreshSteps();}
 async function refreshSteps(){const id=projectId();$('list').replaceChildren();$('detail').textContent='Select a step.';$('runtime').replaceChildren();selected=null;
  if(!id){$('overview').textContent='No registered project. Preview and import project.yaml.';return;}
  remember(id);const filter=$('filter').value;const data=await api({action:'steps',project_id:id,status:filter==='ALL'?null:filter});rows=data.steps;
  const current=rows.find(x=>x.status==='DOING')||rows.find(x=>x.status==='VERIFY');$('overview').textContent=`${rows.length} step(s) · Current: ${current?.step_id||'—'} · ${projects.find(x=>x.project_id===id)?.repository_branch||''}`;
  const table=el('table'),head=el('tr');for(const title of ['Step','Title','Status','Primary Actor','Git','Updated'])head.append(el('th',title));table.append(head);
  for(const row of rows){const tr=el('tr'),actors=row.definition?.actors||{},primary=Object.values(actors).flat()[0]||'—';
   const button=el('button',row.step_id);button.onclick=()=>renderStep(row);const cell=el('td');cell.append(button);tr.append(cell,el('td',row.title));const status=el('td');status.append(badge(row.status));tr.append(status,el('td',primary),el('td',row.result_commit?.slice(0,10)||row.start_commit?.slice(0,10)||'—'),el('td',row.updated_at));table.append(tr);}
  $('list').append(table);if(current)renderStep(current);
 }
 function renderStep(row){selected=row;const root=$('detail');root.replaceChildren();const grid=el('div');grid.className='st-detail-grid';
  const fields=[['Objective',row.objective],['Actors',row.definition?.actors],['Inputs',row.definition?.inputs],['Outputs',row.definition?.outputs],['Completion Criteria',row.definition?.completion_criteria],['Git Branch',row.branch],['Git Start Commit',row.start_commit],['Git Result Commit',row.result_commit],['Status',row.status],['Result',row.result],['Next Step',row.next_step],['Definition Path',row.definition_path],['Definition Version',row.definition_version]];
  for(const [label,value] of fields){grid.append(el('strong',label));grid.append(el('pre',fmt(value)));}root.append(grid);
  const controls=$('runtime');controls.replaceChildren();const action=el('button','Export Current Step Snapshot');action.onclick=()=>task(async()=>{const output=await api({action:'snapshot',project_id:row.project_id,step_id:row.step_id});notice('Snapshot: '+output.path);});controls.append(action);
  if(row.status==='TODO'||row.status==='HOLD'){const start=el('button','Start Step');start.onclick=()=>task(async()=>{await api({action:'status',project_id:row.project_id,step_id:row.step_id,target:'DOING'});await refreshSteps();});controls.append(start);}
  if(row.status==='DOING'){const result=el('textarea');result.rows=7;result.cols=70;result.placeholder='Step Result JSON (B-12 contract)';const commit=el('input');commit.placeholder='Actual local result commit (40 hex)';const verify=el('button','Save Result → VERIFY');verify.onclick=()=>task(async()=>{const value=JSON.parse(result.value);await api({action:'status',project_id:row.project_id,step_id:row.step_id,target:'VERIFY',result:value,result_commit:commit.value.trim()});await refreshSteps();});controls.append(el('p','Verification requires a Step Result and actual commit.'),result,commit,verify);}
  if(row.status==='VERIFY'){const next=el('select');for(const candidate of rows.filter(x=>x.status==='TODO')){const option=el('option',candidate.step_id+' · '+candidate.title);option.value=candidate.step_id;next.append(option);}const accept=el('button','Owner accepted → Start next');accept.disabled=!next.options.length;accept.onclick=()=>task(async()=>{if(!confirm('★maruがこのStepを受理し、次Stepを開始しますか？'))return;await api({action:'accept_next',project_id:row.project_id,previous_id:row.step_id,current_id:next.value,owner_accepted:true});await refreshSteps();});controls.append(next,accept);}
 }
 function showPreview(root,entries,selectable){root.replaceChildren();for(const entry of entries){const row=el('div');row.className='st-preview-row';if(selectable&&['ADD','UPDATE','NO_CHANGE'].includes(entry.action)){const check=el('input');check.type='checkbox';check.checked=entry.action!=='NO_CHANGE';check.dataset.path=entry.path;row.append(check);}row.append(el('strong',`${entry.action} · ${entry.path||entry.id}`));if(entry.status_conflict)row.append(el('p',`${entry.message}: YAML ${entry.yaml_status} / SQLite ${entry.runtime_status} (SQLite kept)`));for(const conflict of entry.conflicts||[]){const p=el('p',conflict);p.className='st-conflict';row.append(p);}for(const change of entry.changes||[])row.append(el('pre',`${change.field}\nYAML: ${fmt(change.yaml)}\nDB: ${fmt(change.current)}\nApplied: ${fmt(change.applied)}`));root.append(row);}}
 $('project').onchange=()=>task(refreshSteps);$('filter').onchange=()=>task(refreshSteps);$('refresh').onclick=()=>task(()=>refreshProjects(projectId()));
 $('sync').onclick=()=>task(async()=>{syncEntries=(await api({action:'sync_preview'})).entries;showPreview($('preview'),syncEntries,true);$('apply-sync').hidden=!syncEntries.some(x=>['ADD','UPDATE'].includes(x.action));notice('YAML preview ready. Select definitions and apply.');});
 $('apply-sync').onclick=()=>task(async()=>{const paths=new Set([...$('preview').querySelectorAll('input:checked')].map(x=>x.dataset.path));const approvals=syncEntries.filter(x=>paths.has(x.path)).map(x=>({path:x.path,fingerprint:x.fingerprint}));if(!approvals.length)return;await api({action:'sync_apply',approvals});notice('Selected YAML definitions applied.');$('apply-sync').hidden=true;await refreshProjects(projectId());});
 async function previewFile(kind){const input=$(kind==='project'?'project-file':'step-file'),file=input.files?.[0];if(!file)throw Error('Choose a YAML file');const text=await file.text(),preview=await api({action:'import_preview',kind,text,filename:file.name});importDraft={kind,text,filename:file.name,preview};showPreview($('import-preview'),[preview],false);$('apply-import').hidden=!['ADD','UPDATE'].includes(preview.action);}
 $('project-preview').onclick=()=>task(()=>previewFile('project'));$('step-preview').onclick=()=>task(()=>previewFile('step'));
 $('apply-import').onclick=()=>task(async()=>{if(!importDraft)return;const {kind,text,filename,preview}=importDraft;await api({action:'import_apply',kind,text,filename,fingerprint:preview.fingerprint});$('apply-import').hidden=true;notice('Definition imported.');await refreshProjects(preview.project_id);});
 $('create').onsubmit=event=>{event.preventDefault();task(async()=>{const fields=Object.fromEntries(new FormData($('create')));await api({action:'create_project',fields});notice('Project created.');await refreshProjects(fields.id);});};
 await refreshProjects(savedProject);return {};
});
