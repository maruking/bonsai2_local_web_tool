(()=>{
const split=s=>s.split(/[,、\n]/).map(v=>v.trim()).filter(Boolean);
let session,draft,savedId;
$('save-studio').onclick=async()=>{
  try{
    session=window.maruStudio();if(!session.job_id)throw Error('先に画像・ファイルを選択してください。');
    if(!session.prompt.trim())throw Error('保存するPromptを入力してください。');
    const result=await api('/api/library',{action:'studio-draft',...session});draft=result.record;
    for(const [id,key] of [['title','title'],['type','type'],['model-type','model_type'],['model','model'],['prompt','prompt'],['negative','negative_prompt'],['memo','memo']])$('save-'+id).value=draft[key]||'';
    $('save-encoders').value=(draft.text_encoders||[]).join(', ');$('save-tags').value=draft.tags.join(', ');
    $('save-reference').hidden=!result.preview;if(result.preview)$('save-reference').src=result.preview;
    $('save-message').textContent='';$('duplicate-option').hidden=true;$('allow-duplicate').checked=false;
    $('studio-save-dialog').showModal();
  }catch(e){$('studio-notice').textContent=e.message}
};
$('cancel-save').onclick=()=>$('studio-save-dialog').close();
$('studio-save-form').onsubmit=async e=>{
  e.preventDefault();$('confirm-save').disabled=true;
  try{
    const record={...draft,title:$('save-title').value,type:$('save-type').value,model_type:$('save-model-type').value,
      model:$('save-model').value,text_encoders:split($('save-encoders').value),tags:split($('save-tags').value),
      prompt:$('save-prompt').value,negative_prompt:$('save-negative').value,memo:$('save-memo').value};
    const result=await api('/api/library',{action:'studio-save',...session,record,allow_duplicate:$('allow-duplicate').checked});
    if(result.possible_duplicate){$('duplicate-option').hidden=false;$('save-message').textContent='Possible duplicate：同じPromptと元画像が保存されています。続ける場合はチェックしてください。';return}
    savedId=result.record.id;$('studio-save-dialog').close();$('studio-notice').textContent='Saved to Prompt Library';$('open-saved').hidden=false;
  }catch(err){$('save-message').textContent=err.message}finally{$('confirm-save').disabled=false}
};
$('open-saved').onclick=()=>window.openMaruLibrary(savedId);
let media=null;
const say=(s)=>$('media-notice').textContent=s;
async function run(btn,fn){btn.disabled=true;try{await fn()}catch(e){say(e.message)}finally{btn.disabled=false}}
$('inspect-media').onclick=()=>run($('inspect-media'),async()=>{
  media=null;$('media-list').replaceChildren();say('Instagramへ問い合わせ中…');
  media=await api('/api/downloader',{action:'inspect',url:$('media-url').value});
  for(const m of media.media){
    const card=document.createElement('article');card.className='media-card';
    const label=document.createElement('label'),check=document.createElement('input');check.type='checkbox';check.value=m.index;check.checked=true;
    label.append(check,document.createTextNode(` ${m.type.toUpperCase()} ${m.index+1}`));
    const detail=document.createElement('p');detail.textContent=`${m.width&&m.height?m.width+' × '+m.height:'Resolution: 不明'} · ${m.duration!=null?m.duration.toFixed(2)+' 秒':'Duration: 不明'} · ${m.file_size!=null?m.file_size+' bytes':'Size: 不明'}`;
    const preview=document.createElement('button');preview.textContent='Preview';
    preview.onclick=()=>run(preview,async()=>{
      say('プレビューを取得中…（変換なし・最大250 MiB）');
      const r=await api('/api/downloader',{action:'preview',id:media.id,indices:[m.index]});if(r.error)throw Error(r.error);
      const item=r.saved[0],view=document.createElement(m.type==='Video'?'video':'img');view.src=item.url;
      if(m.type==='Video'){view.controls=true;view.preload='metadata';view.autoplay=false}else view.alt='Instagram Image '+(m.index+1);
      card.querySelector('video,img')?.remove();card.append(view);say(`Preview ready · ${item.bytes.toLocaleString()} bytes`);
    });
    card.append(label,detail,preview);$('media-list').append(card);
  }
  say(`${media.media.length}件。Previewで表示し、保存するMediaを選択してください。`);
});
async function download(all){if(!media)throw Error('URLを解析してください。');say('保存中…');const indices=[...$('media-list').querySelectorAll('input:checked')].map(e=>Number(e.value));const r=await api('/api/downloader',{action:'save',id:media.id,indices,all});say(r.saved.map(x=>x.path+' · '+x.bytes.toLocaleString()+' bytes').join('\n')+(r.error?'\n'+r.error:'\n保存完了・sidecar JSONを含みます。'))}
$('save-media').onclick=()=>run($('save-media'),()=>download(false));$('save-all-media').onclick=()=>run($('save-all-media'),()=>download(true));
})();
