import {createService} from './service.js';
import {defineFeature} from '/frontend/shell/lifecycle.js';
import {base64} from '/frontend/shared/files.js';
import {copy as copyText} from '/frontend/shared/clipboard.js';
export const {mount,unmount,canLeave,saveDraft}=defineFeature(async context=>{
const {root,scope}=context;
const service=createService(context.api);
const $=id=>root.querySelector('#'+CSS.escape(id));
const refreshStatus=()=>context.runtime.refresh();
const setTimeout=(fn,ms)=>scope.timeout(fn,ms),clearTimeout=id=>scope.clearTimeout(id);
const notice=(id,text,error=false)=>{$(id).textContent=text;$(id).classList.toggle('error',error)};
const b64=file=>base64(file,context.signal);
const split=s=>s.split(/[,、\n]/).map(v=>v.trim()).filter(Boolean);
function link(url,label,download){let a=document.createElement('a');a.href=url;a.textContent=label;if(download)a.download=download;return a}
async function task(button,id,fn){if(button.disabled)return;button.disabled=true;try{await context.operation(fn)}catch(e){notice(id,e.message,true)}finally{button.disabled=false}}
async function clip(text,id){try{await copyText(text);notice(id,'コピーしました。')}catch(e){notice(id,'コピーに失敗しました。テキストを選択してコピーしてください。',true)}}
function badge(button,show){button.querySelector('.vram')?.remove();if(show){let b=document.createElement('span');b.className='vram';b.title='Uses GPU VRAM';b.textContent=' [VRAM]';button.append(b)}}
let info,inputs=[],input=null,crop=[0,0,1,1],preview=new Image(),drag=null,imageBusy=false,lastResult=null;
const canvas=$('crop-canvas'),ctx=canvas.getContext('2d');
function draw(){if(!input||!preview.complete)return;canvas.width=preview.naturalWidth;canvas.height=preview.naturalHeight;ctx.drawImage(preview,0,0);if($('image-operation').value==='crop'){ctx.fillStyle='#18382045';ctx.fillRect(0,0,canvas.width,canvas.height);let [x,y,w,h]=crop.map((v,i)=>v*(i%2?canvas.height:canvas.width));ctx.drawImage(preview,x,y,w,h,x,y,w,h);ctx.strokeStyle='#80b754';ctx.lineWidth=2;ctx.strokeRect(x,y,w,h)}$('crop-details').textContent=input?`範囲: ${Math.round(crop[0]*input.width)}, ${Math.round(crop[1]*input.height)} / ${Math.round(crop[2]*input.width)} × ${Math.round(crop[3]*input.height)} px`:''}
function ratio(){let v=$('crop-ratio').value;if(v==='free'||!input)return null;let [a,b]=v.split(':').map(Number);return a/b*input.height/input.width}
function centerCrop(){let r=ratio();crop=r?(r>1?[0,(1-1/r)/2,1,1/r]:[(1-r)/2,0,r,1]):[0,0,1,1];draw()}
function point(e){let r=canvas.getBoundingClientRect();return [Math.min(1,Math.max(0,(e.clientX-r.left)/r.width)),Math.min(1,Math.max(0,(e.clientY-r.top)/r.height))]}
canvas.onpointerdown=e=>{if(!input||$('image-operation').value!=='crop')return;drag=point(e);canvas.setPointerCapture(e.pointerId)};
canvas.onpointermove=e=>{if(!drag)return;let p=point(e),w=Math.abs(p[0]-drag[0]),h=Math.abs(p[1]-drag[1]),r=ratio();if(r){if(w/h>r)w=h*r;else h=w/r}crop=[p[0]<drag[0]?drag[0]-w:drag[0],p[1]<drag[1]?drag[1]-h:drag[1],w,h];draw()};
canvas.onpointerup=()=>{drag=null;if(crop[2]<.001||crop[3]<.001)centerCrop()};canvas.onpointercancel=()=>{drag=null};
function selectImage(id){input=inputs.find(x=>x.id===id);if(!input)return;$('images-details').textContent=`${input.name} · ${input.input_format} · Original ${input.width} × ${input.height}${input.alpha?' · Alpha':''}`;preview.onload=()=>centerCrop();preview.src=input.preview;if($('aspect-lock').checked)$('image-height').value=Math.max(1,Math.round(Number($('image-width').value)*input.height/input.width))}
$('images-list').onchange=e=>selectImage(e.target.value);$('crop-ratio').onchange=centerCrop;
$('image-width').oninput=()=>{if(input&&$('aspect-lock').checked)$('image-height').value=Math.max(1,Math.round(Number($('image-width').value)*input.height/input.width))};
$('image-height').oninput=()=>{if(input&&$('aspect-lock').checked)$('image-width').value=Math.max(1,Math.round(Number($('image-height').value)*input.width/input.height))};
$('size-preset').onchange=e=>{if(e.target.value==='custom')return;let [w,h]=e.target.value.split('x');$('image-width').value=w;$('image-height').value=h;$('aspect-lock').checked=false};
function options(){let op=$('image-operation').value;for(let key of ['resize','crop','upscale','background'])$(key+'-options').hidden=op!==key;$('format-options').hidden=op==='background';let selected=info?.images.models.find(m=>m.id===$(op==='upscale'?'upscale-model':'background-model').value&&m.kind===op);badge($('process-images'),!!selected?.gpu);$('image-gpu-note').textContent=selected?.gpu?'GPUを使用します。空きVRAMを確認し、処理終了後にworkerを終了。Bonsaiは自動停止しません。':'CPU処理 · Bonsaiを起動しません';draw()}
function formatOptions(){let f=$('output-format').value;$('quality-option').hidden=f==='PNG';$('jpeg-option').hidden=f!=='JPEG'}
$('image-operation').onchange=options;$('output-format').onchange=formatOptions;
async function upload(files){if(imageBusy)return;if(inputs.length+files.length>20)return notice('images-notice','一度に最大20枚までです。',true);imageBusy=true;try{for(let file of files){if(file.size>info.images.limits.max_upload_bytes)throw Error('24 MiBを超える画像です: '+file.name);notice('images-notice','読込中: '+file.name);let item=await service.upload({name:file.name,data:await b64(file)});inputs.push(item);$('images-list').append(new Option(item.name,item.id))}if(inputs.length){$('images-list').value=inputs[0].id;selectImage(inputs[0].id)}notice('images-notice',inputs.length+'枚を追加しました。Bonsaiは起動しません。')}catch(e){notice('images-notice',e.message,true)}finally{imageBusy=false}}
$('images-input').onchange=e=>upload([...e.target.files]);let drop=$('images-drop');drop.ondragover=e=>{e.preventDefault();drop.classList.add('over')};drop.ondragleave=()=>drop.classList.remove('over');drop.ondrop=e=>{e.preventDefault();drop.classList.remove('over');upload([...e.dataTransfer.files])};
$('clear-images').onclick=()=>{if(imageBusy)return;inputs=[];input=null;$('images-list').replaceChildren();ctx.clearRect(0,0,canvas.width,canvas.height);$('images-details').textContent='画像未選択';$('images-input').value=''};
let activeJobId=localStorage.getItem('maru:image_tools:job');
let pollTimer=null;
async function pollJob(){if(!activeJobId||context.signal.aborted)return;try{const result=await service.job(activeJobId);lastResult=result;renderResults(result);notice('images-notice',`${result.status} · ${result.completed} / ${result.total}`+(result.error?' · '+result.error:''),!!result.error);if(['queued','running','cancel_requested'].includes(result.status))pollTimer=scope.timeout(pollJob,1000);else refreshStatus();}catch(e){if(e.name!=='AbortError')notice('images-notice',e.message,true);}}
$('process-images').onclick=()=>task($('process-images'),'images-notice',async()=>{if(imageBusy)throw Error('画像読込中です');if(!inputs.length)throw Error('画像を選択してください');let operation=$('image-operation').value;let body={ids:inputs.map(x=>x.id),operation,width:Number($('image-width').value),height:Number($('image-height').value),aspect_lock:$('aspect-lock').checked,crop,format:$('output-format').value,quality:Number($('output-quality').value),background:$('jpeg-background').value,scale:Number($('upscale-scale').value),model:$(operation==='upscale'?'upscale-model':'background-model').value};const result=await service.process(body);activeJobId=result.id;localStorage.setItem('maru:image_tools:job',activeJobId);if(pollTimer)scope.clearTimeout(pollTimer);await pollJob();});

function renderResults(result){let box=$('image-results');box.replaceChildren();for(let out of result.outputs){let card=document.createElement('div');card.className='image-output';let before=inputs.find(i=>i.name===out.input),pic=document.createElement('img');pic.src=out.url;pic.alt=out.filename;let text=document.createElement('p');text.textContent=out.input+'\n'+out.original_resolution.join(' × ')+' → '+out.output_resolution.join(' × ')+` · ${out.seconds.toFixed(2)}秒`;let pair=document.createElement('div');pair.className='before-after';if(before){let original=document.createElement('img');original.src=before.preview;original.alt='Before';let caption=document.createElement('small');caption.textContent='Before';let frame=document.createElement('div');frame.append(caption,original);pair.append(frame)}let frame=document.createElement('div'),caption=document.createElement('small');caption.textContent='After';frame.append(caption,pic);pair.append(frame);card.append(pair,text,link(out.url,'Save '+out.format,out.filename));if(before)card.append(' / ',link(before.preview,'Before'));if(out.mask_url)card.append(' / ',link(out.mask_url,'Alpha Mask','mask.png'));box.append(card)}if(result.outputs.length&&result.zip_url)box.prepend(link(result.zip_url,'全出力をZIPで保存','outputs.zip'));}
info=await service.info();for(let fmt of info.images.formats)$('output-format').append(new Option(fmt,fmt));for(let kind of ['upscale','background']){let models=info.images.models.filter(m=>m.kind===kind);for(let m of models)$(kind+'-model').append(new Option(m.label+(m.gpu?' [VRAM]':'')+(m.ready?'':' · 未配置'),m.id));function readiness(){let m=models.find(x=>x.id===$(kind+'-model').value);$(kind+'-readiness').textContent=m?.ready?'配置済み':(m?.missing||[]).join('\n');options()}$(kind+'-model').onchange=readiness;readiness()}formatOptions();
if(activeJobId)scope.timeout(pollJob,0);
return {canLeave:()=>!imageBusy,snapshot:()=>({inputs,inputId:input?.id,crop,lastResult,activeJobId}),
 restore:s=>{activeJobId=s.activeJobId||activeJobId;inputs=s.inputs;crop=s.crop;lastResult=s.lastResult;for(const item of inputs)$('images-list').append(new Option(item.name,item.id));if(s.inputId){selectImage(s.inputId);preview.onload=draw;}if(lastResult)renderResults(lastResult);},
 afterRestore:()=>{options();formatOptions();},dispose:()=>{preview.onload=null;preview.src='';}};

});
