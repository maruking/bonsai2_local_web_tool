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
  media=await service.action({action:'inspect',url:$('media-url').value});
  renderMedia();
  say(`${media.media.length}件。Previewで表示し、保存するMediaを選択してください。`);
});
async function download(all){if(!media)throw Error('URLを解析してください。');say('保存中…');const indices=[...$('media-list').querySelectorAll('input:checked')].map(e=>Number(e.value));const r=await service.action({action:'save',id:media.id,indices,all});say(r.saved.map(x=>x.path+' · '+x.bytes.toLocaleString()+' bytes').join('\n')+(r.error?'\n'+r.error:'\n保存完了・sidecar JSONを含みます。'))}
$('save-media').onclick=()=>run($('save-media'),()=>download(false));$('save-all-media').onclick=()=>run($('save-all-media'),()=>download(true));

function renderMedia(){  for(const m of media.media){
    const card=document.createElement('article');card.className='media-card';
    const label=document.createElement('label'),check=document.createElement('input');check.type='checkbox';check.value=m.index;check.checked=true;check.dataset.draftKey="media:"+m.index;
    label.append(check,document.createTextNode(` ${m.type.toUpperCase()} ${m.index+1}`));
    const detail=document.createElement('p');detail.textContent=`${m.width&&m.height?m.width+' × '+m.height:'Resolution: 不明'} · ${m.duration!=null?m.duration.toFixed(2)+' 秒':'Duration: 不明'} · ${m.file_size!=null?m.file_size+' bytes':'Size: 不明'}`;
    const preview=document.createElement('button');preview.textContent='Preview';
    preview.onclick=()=>run(preview,async()=>{
      say('プレビューを取得中…（変換なし・最大250 MiB）');
      const r=await service.action({action:'preview',id:media.id,indices:[m.index]});if(r.error)throw Error(r.error);
      const item=r.saved[0],view=document.createElement(m.type==='Video'?'video':'img');view.src=item.url;
      if(m.type==='Video'){view.controls=true;view.preload='metadata';view.autoplay=false}else view.alt='Instagram Image '+(m.index+1);
      card.querySelector('video,img')?.remove();card.append(view);say(`Preview ready · ${item.bytes.toLocaleString()} bytes`);
    });
    card.append(label,detail,preview);$('media-list').append(card);
  }
}
$('save-directory').onclick=()=>run($('save-directory'),async()=>{let r=await service.action({action:'settings',directory:$('media-directory').value});say('保存先: '+r.directory)});
const settings=await service.action({action:'settings'});$('media-directory').value=settings.directory;
return {snapshot:()=>({media}),restore:s=>{media=s.media;if(media)renderMedia();}};
});
