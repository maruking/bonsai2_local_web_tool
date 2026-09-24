import {jobClient} from '/frontend/shared/job-client.js';
import {createService} from './service.js';
import {bindOperation} from '/frontend/shared/operation-state.js';
import {defineFeature} from '/frontend/shell/lifecycle.js';
import {uploadSource} from '/frontend/shared/files.js';
import {copy as copyText} from '/frontend/shared/clipboard.js';
export const {mount,unmount,canLeave,saveDraft}=defineFeature(async context=>{
const {root,scope}=context;
const service=createService(context.api);
const $=id=>root.querySelector('#'+CSS.escape(id));
const refreshStatus=()=>context.runtime.refresh();
const setTimeout=(fn,ms)=>scope.timeout(fn,ms),clearTimeout=id=>scope.clearTimeout(id);
let busy=false;function setBusy(value){busy=value;}
let job=null,rows=[],output='',outputKind='';
const studioSession=()=>({job_id:job?.id,target:$('prompt-target').value,selected_tags:selectedTags(),prompt:$('studio-output').value,output_kind:outputKind});
const say=(text,error=false)=>{$('studio-notice').textContent=text;$('studio-notice').classList.toggle('error',error)};
async function jobs(){let list=await service.jobs();$('job-list').replaceChildren(new Option('保存済みファイル',''));for(let j of list)$('job-list').appendChild(new Option(j.name+' · '+j.id.slice(0,6),j.id));if(job)$('job-list').value=job.id}
function selectedTags(){return [...$('tag-list').querySelectorAll('input:checked')].map(e=>e.value)}
function showTags(){rows=job?.tags?[...job.tags.character,...job.tags.general]:[];$('tag-list').replaceChildren();for(let r of rows){let label=document.createElement('label'),input=document.createElement('input'),name=document.createElement('span'),score=document.createElement('small');input.type='checkbox';input.checked=true;input.value=r.tag;input.dataset.draftKey='tag:'+r.tag;name.textContent=r.tag;score.textContent=(r.confidence*100).toFixed(1)+'%'+(r.category===4?' character':'');label.append(input,name,score);$('tag-list').append(label)}if(job?.tags){$('rating').textContent='Rating: '+job.tags.rating.map(r=>r.tag+' '+(r.confidence*100).toFixed(1)+'%').join(' / ');let m=job.tags.metrics;$('tag-metrics').textContent=`CPU · load ${m.load_seconds.toFixed(2)}秒 · inference ${m.inference_seconds.toFixed(2)}秒 · worker終了済み${job.tags.cached?' · キャッシュ使用':''}`}else{$('rating').textContent='Rating・confidenceを別表示します';$('tag-metrics').textContent=''}}
function render(j){let previous=job?.id===j.id&&job?.tags?selectedTags():null;job=j;$('file-details').textContent=`${j.name} · ${(j.bytes/1024).toFixed(1)} KiB · Job ${j.id.slice(0,8)}`;$('image-preview').hidden=j.kind!=='image';if(j.preview)$('image-preview').src=j.preview;showTags();if(previous!==null)$('tag-list').querySelectorAll('input').forEach(e=>e.checked=previous.includes(e.value));let links=$('exports');links.replaceChildren();let names=['job.json'];if(j.tags)names.push('tags.txt');if(j.analyses.length)names.push('analysis.md');for(let target of Object.keys(j.prompts))names.push('prompt-'+target+'.txt');for(let name of names){let a=document.createElement('a');a.href='/api/workbench/export/'+j.id+'/'+name;a.download=name;a.textContent=name;links.append(a)}let last=Object.values(j.prompts).at(-1)||j.analyses.at(-1);output=last?.output||'';$('studio-output').value=output;outputKind=last?'saved-result':''}
async function run(fn){if(busy)return;setBusy(true);root.querySelectorAll('#studio button,#studio input,#studio select,#job-list').forEach(e=>e.disabled=true);say('処理中… Vision・自然文生成は必要に応じてモデルをロードします。');try{await context.operation(fn);await jobs()}catch(e){say(e.message,true)}finally{root.querySelectorAll('#studio button,#studio input,#studio select,#job-list').forEach(e=>e.disabled=false);setBusy(false);refreshStatus()}}
function payload(action){let b={action,job_id:job?.id,target:$('prompt-target').value,general_threshold:Number($('general-threshold').value),character_threshold:Number($('character-threshold').value),pony_extras:$('pony-extras').checked,question:$('analysis-question').value};if(job?.tags)b.selected_tags=selectedTags();return b}
async function act(action){outputKind=action;if(!job&&action!=='convert')throw Error('ファイルを選択してください。');let b=payload(action);if(action==='convert')b.text=$('text-source').value;await background.submit('action',b,{action,recordId:context.recordId});say('Jobを投入しました。別のFeatureへ移動できます。');}
function finished(r,{action,recordId}){if(context.recordId&&context.recordId!==recordId)return;render(r.job);outputKind=action;if(action==='tags'){output=selectedTags().join(', ');$('studio-output').value=output;say('WD14完了。Bonsaiを起動せず、CPU workerを終了しました。');}else{output=action==='compare'?Object.entries(r.result).map(([k,v])=>'['+k+']\n'+v.output).join('\n\n'):r.result.output;$('studio-output').value=output;say('完了。結果はこのPCのJobフォルダに保存しました。')}}
const background=jobClient(context,'workbench',j=>say(j.status+' · '+(j.message||j.error||''),!!j.error),finished);
async function upload(file){if(!file)return;await run(async()=>{if(file.size>8388608)throw Error('ファイルが8 MiBを超えています。');render(await uploadSource(file,service.upload,context.signal));context.adoptRecord(job.id);output='';$('studio-output').value='';say('保存しました。ファイルは読み取り専用で解析します。');if(job.kind==='image'&&$('auto-tag').checked)await act('tags')})}
$('upload-file').onchange=e=>upload(e.target.files[0]);let drop=$('drop-zone');drop.ondragover=e=>{e.preventDefault();drop.classList.add('over')};drop.ondragleave=()=>drop.classList.remove('over');drop.ondrop=e=>{e.preventDefault();drop.classList.remove('over');upload(e.dataTransfer.files[0])};
$('job-list').onchange=e=>{if(e.target.value)context.navigate('workbench',e.target.value)};
for(let [id,action] of [['run-tags','tags'],['analyze-file','analyze'],['make-prompt','prompt'],['compare-prompts','compare'],['convert-text','convert']])$(id).onclick=()=>run(()=>act(action));
async function copy(text){try{await copyText(text);say('コピーしました。')}catch(e){say('コピーできませんでした: '+e.message,true)}}
$('copy-all').onclick=()=>copy(rows.map(r=>r.tag).join(', '));$('copy-selected').onclick=()=>copy(selectedTags().join(', '));$('copy-output').onclick=()=>copy($('studio-output').value);$('clear-tags').onclick=()=>{$('tag-list').querySelectorAll('input').forEach(e=>e.checked=false);say('選択を解除しました。元のWD14結果は保存されています。')};
let info=await service.info();for(let [key,p] of Object.entries(info.presets))$('prompt-target').append(new Option(p.label,key));$('prompt-target').value='sdxl';say(`WD14: ${info.wd14_ready?'配置済み・CPU':'未配置'} / Vision Q8: ${info.vision_ready?'配置済み':'未配置'} · アイドル時にVRAMを自動解放`);await jobs()
const split=s=>s.split(/[,、\n]/).map(v=>v.trim()).filter(Boolean);
let session,draft,savedId;
$('save-studio').onclick=async()=>{
  scope.busy++;try{
    session=studioSession();if(!session.job_id)throw Error('先に画像・ファイルを選択してください。');
    if(!session.prompt.trim())throw Error('保存するPromptを入力してください。');
    const result=await service.library({action:'studio-draft',...session});draft=result.record;
    for(const [id,key] of [['title','title'],['type','type'],['model-type','model_type'],['model','model'],['prompt','prompt'],['negative','negative_prompt'],['memo','memo']])$('save-'+id).value=draft[key]||'';
    $('save-encoders').value=(draft.text_encoders||[]).join(', ');$('save-tags').value=draft.tags.join(', ');
    $('save-reference').hidden=!result.preview;if(result.preview)$('save-reference').src=result.preview;
    $('save-message').textContent='';$('duplicate-option').hidden=true;$('allow-duplicate').checked=false;
    $('studio-save-dialog').showModal();
  }catch(e){$('studio-notice').textContent=e.message}finally{scope.busy--;}
};
$('cancel-save').onclick=()=>$('studio-save-dialog').close();
$('studio-save-form').onsubmit=async e=>{
  e.preventDefault();$('confirm-save').disabled=true;
  try{
    const record={...draft,title:$('save-title').value,type:$('save-type').value,model_type:$('save-model-type').value,
      model:$('save-model').value,text_encoders:split($('save-encoders').value),tags:split($('save-tags').value),
      prompt:$('save-prompt').value,negative_prompt:$('save-negative').value,memo:$('save-memo').value};
    const result=await service.library({action:'studio-save',...session,record,allow_duplicate:$('allow-duplicate').checked});
    if(result.possible_duplicate){$('duplicate-option').hidden=false;$('save-message').textContent='Possible duplicate：同じPromptと元画像が保存されています。続ける場合はチェックしてください。';return}
    savedId=result.record.id;$('studio-save-dialog').close();$('studio-notice').textContent='Saved to Prompt Library';$('open-saved').hidden=false;
  }catch(err){$('save-message').textContent=err.message}finally{$('confirm-save').disabled=false}
};
$('open-saved').onclick=()=>context.navigate('prompt_library',savedId);

if(context.recordId&&!context.saved)render(await service.job(context.recordId));
background.resume();
bindOperation(context,$('analyze-file'),'analyze',()=>({available:info.vision_ready,reason:'Vision model unavailable'}));
bindOperation(context,$('run-tags'),'tags',()=>({available:info.wd14_ready,reason:'WD14 model unavailable'}));
const promptBadge=bindOperation(context,$('make-prompt'),'prompt',()=>({vram:['sdxl','pony'].includes($('prompt-target').value)?'none':'required',runtime:['sdxl','pony'].includes($('prompt-target').value)?null:'bonsai'}));
context.scope.on($('prompt-target'),'change',promptBadge);
bindOperation(context,$('compare-prompts'),'compare');bindOperation(context,$('convert-text'),'convert');
return {canLeave:()=>!busy&&!$('studio-save-dialog').open,
 snapshot:()=>({job,outputKind,session,draft,savedId}),
 restore:s=>{if(s.job)render(s.job);outputKind=s.outputKind;session=s.session;draft=s.draft;savedId=s.savedId;$('open-saved').hidden=!savedId;}};

});
