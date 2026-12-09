import {createJobIndicator} from '../shared/job-status.js';
import {request,requestCounts} from '../shared/api.js';
import {DraftStore} from '../shared/draft-store.js';
import {notifications} from '../shared/notifications.js';
import {createRuntime} from '../shared/runtime-status.js';
import {buildNavigation,selectNavigation} from './navigation.js';
import {createRouter,routeHash} from './router.js';
import {loadFeature} from './feature-loader.js';
import {diagnostics} from './lifecycle.js';

const host=document.getElementById('feature-root'),nav=document.getElementById('navigation');
const sidebar = document.getElementById('workbench-sidebar');
const sidebarToggle = document.getElementById('sidebar-toggle');
sidebarToggle.addEventListener('click', () => {
  const expanded = sidebar.hidden;
  sidebar.hidden = !expanded;
  sidebarToggle.setAttribute('aria-expanded', String(expanded));
  const label = expanded ? 'メニューを閉じる' : 'メニューを開く';
  sidebarToggle.setAttribute('aria-label', label);
  sidebarToggle.title = label;
});
const notices=notifications(document.getElementById('notifications')),drafts=new DraftStore();
const runtime=createRuntime(message=>notices.show('状態取得: '+message,true));
let jobIndicator;
let features=[],current=null,acceptedHash='',controller=null,queue=Promise.resolve(),sequence=0;
function message(title,detail){const section=document.createElement('section'),h=document.createElement('h2'),p=document.createElement('p');section.className='route-message';h.textContent=title;p.textContent=detail;section.append(h,p);host.replaceChildren(section);}
function debug(){const resources=diagnostics();document.documentElement.dataset.lifecycle=JSON.stringify({...resources,...runtime.diagnostics(),requests:requestCounts()});}
runtime.subscribe(state=>{
  if(!state)return;document.getElementById('bonsai-status').textContent='Bonsai: '+state.bonsai;
  document.getElementById('status-dot').className='status-dot '+(state.bonsai==='ACTIVE'?'active':'off');
  document.getElementById('gpu-summary').textContent=`${state.gpu.name} · ${(state.gpu.used_mib/1024).toFixed(1)} / ${(state.gpu.total_mib/1024).toFixed(1)} GB VRAM`;
  debug();if(current){current.root.inert=false;current.root.dataset.mounted='true';}
});
for(const action of ['start','stop'])document.getElementById(action+'-model').onclick=async()=>{
  const buttons=[document.getElementById('start-model'),document.getElementById('stop-model')];buttons.forEach(b=>b.disabled=true);
  try{await request('/api/'+action,{});await runtime.refresh();notices.show(action==='start'?'Bonsaiを起動しました。':'Bonsai停止・VRAM解放を確認しました。');}
  catch(error){notices.show(error.message,true);}finally{buttons.forEach(b=>b.disabled=false);}
};
function navigate(id,recordId){const feature=features.find(f=>f.id===id);if(!feature){notices.show('Feature not registered: '+id,true);return;}location.hash=routeHash(feature,recordId);}
async function transition(route,hash,ticket){
  if(ticket!==sequence)return;
  if(current&&!await current.canLeave()){
    history.replaceState(null,'',acceptedHash||'#');notices.show('処理中です。完了してから画面を切り替えてください。',true);return;
  }
  await current?.unmount();current=null;if(ticket!==sequence)return;
  const feature=features.find(f=>f.page_route===route.path);acceptedHash=hash;
  selectNavigation(nav,feature?.id);notices.show('');
  if(!feature){message('Feature Not Found','このrouteは登録されていません。Navigationから選択してください。');debug();return;}
  if(feature.status!=='enabled'){message(feature.status==='disabled'?'Feature Disabled':'Feature Unavailable',feature.errors.join('; ')||'設定で無効になっています。保存済みデータは保持されています。');debug();return;}
  controller=new AbortController();message('Loading…',feature.name);
  try{
    current=await loadFeature(feature,host,{recordId:route.recordId,navigate,notifications:notices,runtime,drafts,
      replaceRecord:(id,recordId)=>{const f=features.find(f=>f.id===id);acceptedHash=routeHash(f,recordId);history.replaceState(null,'',acceptedHash);},
      featureAvailable:id=>features.some(f=>f.id===id&&f.status==='enabled')},controller.signal);
  }catch(error){if(error.name!=='AbortError'){console.error('Feature Failed to Load',feature.id,error);message('Feature Failed to Load',error.message);}}
  debug();if(current){current.root.inert=false;current.root.dataset.mounted='true';}
}
const router=createRouter((route,hash)=>{const ticket=++sequence;if(!current)controller?.abort();queue=queue.then(()=>transition(route,hash,ticket)).catch(error=>{console.error(error);message('Feature Failed to Load',error.message);});});
addEventListener('beforeunload',()=>current?.saveDraft());
addEventListener('pagehide',event=>{if(!event.persisted){controller?.abort();runtime.stop();jobIndicator?.stop();router.dispose();}});
addEventListener('pageshow',event=>{if(event.persisted)runtime.refresh();});
try{
  const registry=await request('/api/features');features=registry.features;buildNavigation(nav,features);
  if(!location.hash){const first=features.filter(f=>f.status==='enabled').sort((a,b)=>a.order-b.order)[0];if(first)history.replaceState(null,'',routeHash(first));}
  if(features.some(f=>f.id==='jobs'&&f.status==='enabled'))jobIndicator=createJobIndicator(document.getElementById('gpu-summary'));
  runtime.start();router.start();
}catch(error){console.error(error);message('Workbench Failed to Load',error.message);}
