import {createService} from './service.js';
import {bindOperation} from '/frontend/shared/operation-state.js';
import {defineFeature} from '/frontend/shell/lifecycle.js';
export const {mount,unmount,canLeave,saveDraft}=defineFeature(async context=>{
const {root,scope}=context;
const service=createService(context.api);
const $=id=>root.querySelector('#'+CSS.escape(id));
const refreshStatus=()=>context.runtime.refresh();
const setTimeout=(fn,ms)=>scope.timeout(fn,ms),clearTimeout=id=>scope.clearTimeout(id);
let presets={},selected=null,busy=false,messages=[];
function notice(text,error=false){$('notice').textContent=text;$('notice').classList.toggle('error',error)}
function setBusy(value){busy=value;$('send').disabled=value;$('new-chat').disabled=value}
let chatOffset=0;
async function refreshChats(){let rows=await service.page(chatOffset),box=$('chat-list');box.replaceChildren();for(let row of rows){let b=document.createElement('button');b.type='button';b.textContent=row.title;b.classList.toggle('selected',selected===row.id);b.onclick=()=>context.navigate('chat',row.id);box.appendChild(b)}for(const [label,delta] of [['Previous',-50],['Next',50]]){const b=document.createElement('button');b.textContent=label;b.disabled=delta<0?chatOffset===0:rows.length<50;b.onclick=()=>{chatOffset=Math.max(0,chatOffset+delta);refreshChats()};box.append(b)}}
function addMessage(role,content,meta){let row=document.createElement('article');row.className='message '+role;let avatar=document.createElement('span');avatar.className='avatar';avatar.textContent=role==='assistant'?'盆':'人';let wrap=document.createElement('div');let bubble=document.createElement('div');bubble.className='bubble';bubble.textContent=content;wrap.appendChild(bubble);if(meta&&meta.ttft_seconds!=null){let sub=document.createElement('div');sub.className='meta';let t=meta.tokens_per_second;sub.textContent=`TTFT ${meta.ttft_seconds.toFixed(2)}秒${t?' · '+t.toFixed(1)+' tok/s':''}${meta.cold_start?' · Model load '+meta.cold_start.health_seconds.toFixed(2)+'秒':''}`;wrap.appendChild(sub)}row.append(avatar,wrap);$('messages').appendChild(row);$('messages').scrollTop=$('messages').scrollHeight}
async function openChat(id){let chat=await service.chat(id);selected=id;messages=chat.messages;$('preset').value=chat.preset;setPreset();$('messages').replaceChildren();for(let msg of chat.messages)addMessage(msg.role,msg.content,msg.meta);if(chat.messages.length===0)notice('新しい会話です。プリセットを選んでメッセージを送信してください。');await refreshChats()}
async function newChat(){let chat=await service.chats({preset:$('preset').value||'general'});selected=chat.id;messages=[];$('messages').replaceChildren();context.adoptRecord(chat.id);await refreshChats()}
function setPreset(reset=true){let p=presets[$('preset').value];if(!p)return;$('preset-description').textContent=p.description;if(reset){$('temperature').value=p.temperature;$('top-p').value=p.top_p;$('max-tokens').value=p.max_tokens}}
async function send(){if(busy)return;let content=$('prompt').value.trim();if(!content)return;setBusy(true);notice('応答を生成しています。BonsaiがOFFの場合は自動でロードします。');try{if(!selected)await newChat();let body={chat_id:selected,preset:$('preset').value,content,temperature:Number($('temperature').value),top_p:Number($('top-p').value),max_tokens:Number($('max-tokens').value)};let result=await service.send(body);$('prompt').value='';messages=result.chat.messages;$('messages').replaceChildren();for(let msg of messages)addMessage(msg.role,msg.content,msg.meta);notice(result.meta.cold_start?'Bonsaiをロードして応答しました。':'ローカルAPIから応答しました。');await refreshChats()}catch(e){notice(e.message,true)}finally{setBusy(false);refreshStatus()}}
async function init(){presets=await service.presets();for(let [key,p] of Object.entries(presets)){let option=document.createElement('option');option.value=key;option.textContent=p.label;$('preset').appendChild(option)}setPreset();$('preset').onchange=()=>setPreset();$('new-chat').onclick=()=>{if(!busy)context.navigate('chat',null)};$('composer').onsubmit=e=>{e.preventDefault();send()};$('prompt').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();send()}};root.querySelectorAll('.chip').forEach(b=>b.onclick=()=>{$('prompt').value=b.dataset.prompt;$('prompt').focus()});await refreshChats();}

await init();
if(context.recordId&&!context.saved)await openChat(context.recordId);
bindOperation(context,$('send'),'chat');
return {canLeave:()=>!busy,snapshot:()=>({selected,messages}),
 restore:s=>{selected=s.selected;messages=s.messages;if(selected){$('messages').replaceChildren();for(const m of messages)addMessage(m.role,m.content,m.meta);}},
 afterRestore:()=>setPreset(false),runtime:s=>{if(s)$('composer-hint').textContent=s.bonsai==='ACTIVE'&&s.idle_seconds_remaining!=null&&!busy?`自動Unloadまで約${Math.ceil(s.idle_seconds_remaining/60)}分 · Enterで送信`:'Enterで送信 · Shift+Enterで改行';}};

});
