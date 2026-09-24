import {jobClient} from '/frontend/shared/job-client.js';
import {createService} from './service.js';
import {defineFeature} from '/frontend/shell/lifecycle.js';
export const {mount,unmount,canLeave,saveDraft}=defineFeature(async context=>{
const {root,scope}=context;
const service=createService(context.api);
const $=id=>root.querySelector('#'+CSS.escape(id));
const refreshStatus=()=>context.runtime.refresh();
const setTimeout=(fn,ms)=>scope.timeout(fn,ms),clearTimeout=id=>scope.clearTimeout(id);
let media=null;
const say=(s)=>$('media-notice').textContent=s;
async function run(btn,fn){btn.disabled=true;try{await context.operation(fn)}catch(e){say(e.message)}finally{btn.disabled=false}}
$('inspect-media').onclick=()=>run($('inspect-media'),async()=>{
  media=null;$('media-list').replaceChildren();say('Instagramへ問い合わせ中…');
  await background.submit('action',{action:'inspect',url:$('media-url').value},{action:'inspect'});
});
async function download(all){if(!media)throw Error('URLを解析してください。');say('保存中…');const indices=[...$('media-list').querySelectorAll('input:checked')].map(e=>Number(e.value));await background.submit('action',{action:'save',id:media.id,indices,all},{action:'save'});say('保存Jobを投入しました。別のFeatureへ移動できます。')}
$('save-media').onclick=()=>run($('save-media'),()=>download(false));$('save-all-media').onclick=()=>run($('save-all-media'),()=>download(true));

function renderMedia(){ $('media-list').replaceChildren(); for(const m of media.media){
    const card=document.createElement('article');card.className='media-card';
    const label=document.createElement('label'),check=document.createElement('input');check.type='checkbox';check.value=m.index;check.checked=true;check.dataset.draftKey="media:"+m.index;
    label.append(check,document.createTextNode(` ${m.type.toUpperCase()} ${m.index+1}`));
    const detail=document.createElement('p');detail.textContent=`${m.width&&m.height?m.width+' × '+m.height:'Resolution: 不明'} · ${m.duration!=null?m.duration.toFixed(2)+' 秒':'Duration: 不明'} · ${m.file_size!=null?m.file_size+' bytes':'Size: 不明'}`;
    const preview=document.createElement('button');preview.textContent='Preview';
    preview.onclick=()=>run(preview,async()=>{
      say('プレビューを取得中…（変換なし・最大250 MiB）');
      await background.submit('action',{action:'preview',id:media.id,indices:[m.index]},{action:'preview',index:m.index,type:m.type});
    });
    card.append(label,detail,preview);$('media-list').append(card);
  }
}
const background=jobClient(context,'media_downloader',j=>say(j.status+' · '+(j.error||j.message||'')),async(r,meta)=>{
 if(meta.action==='inspect'){media=r;renderMedia();say(`${media.media.length}件。Previewで表示し、保存するMediaを選択してください。`);}
 else if(meta.action==='preview'){
  const item=r.saved[0],card=[...$('media-list').querySelectorAll('.media-card')].find(c=>c.querySelector('input')?.value===String(meta.index));
  if(card){const view=document.createElement(meta.type==='Video'?'video':'img');view.src=item.url;if(meta.type==='Video'){view.controls=true;view.preload='metadata';}else view.alt='Instagram Image '+(meta.index+1);card.querySelector('video,img')?.remove();card.append(view);}
  say(`Preview ready · ${item.bytes.toLocaleString()} bytes`);
 }else say(r.saved.map(x=>x.path+' · '+x.bytes.toLocaleString()+' bytes').join('\n')+'\n保存完了・sidecar JSONを含みます。');
});
background.resume();
$('save-directory').onclick=()=>run($('save-directory'),async()=>{let r=await service.action({action:'settings',directory:$('media-directory').value});say('保存先: '+r.directory)});
const settings=await service.action({action:'settings'});$('media-directory').value=settings.directory;
return {snapshot:()=>({media}),restore:s=>{media=s.media;if(media)renderMedia();}};
});
