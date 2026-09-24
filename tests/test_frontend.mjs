import test from 'node:test';
import assert from 'node:assert/strict';
import {DraftStore,readForms,restoreForms} from '../frontend/shared/draft-store.js';
import {createScope,defineFeature,diagnostics} from '../frontend/shell/lifecycle.js';
import {parseHash,routeHash} from '../frontend/shell/router.js';
import {request} from '../frontend/shared/api.js';
import {createRuntime} from '../frontend/shared/runtime-status.js';

test('hash routing encodes record identity, unknown paths terminate',()=>{
 const feature={page_route:'/character'};
 assert.deepEqual(parseHash(routeHash(feature,'a /?#日本')), {path:'/character',recordId:'a /?#日本'});
 assert.equal(parseHash('#/abcxyz').path,'/abcxyz');
});
test('drafts isolate feature/record identities and copy snapshots',()=>{
 const store=new DraftStore(),state={text:'<script>literal</script>'};store.set('a','one',state);state.text='changed';
 store.set('a','two',{text:'second'});store.set('b','one',{text:'other'});
 assert.equal(store.get('a','one').text,'<script>literal</script>');assert.equal(store.get('a','two').text,'second');
 store.clear('a','one');assert.equal(store.get('a','one'),undefined);assert.equal(store.get('b','one').text,'other');
});
test('20 mount/unmount cycles clean listeners, timers, URLs, aborts and busy state',async()=>{
 const drafts=new DraftStore(),target=new EventTarget();let events=0,disposals=0;
 const root={querySelectorAll:()=>[]};
 const feature=defineFeature(ctx=>{ctx.scope.on(target,'ping',()=>events++);ctx.scope.timeout(()=>assert.fail('leaked timer'),60000);ctx.scope.objectURL(new Blob(['x']));return {snapshot:()=>({text:'kept'}),dispose:()=>disposals++};});
 for(let i=0;i<20;i++){
  const scope=createScope();await feature.mount({scope,root,drafts,featureMetadata:{id:'test'},recordId:'r',runtime:{},replaceRecord:()=>{}});
  target.dispatchEvent(new Event('ping'));assert.equal(events,i+1);
  let release;const work=scope.operation(()=>new Promise(r=>release=r));assert.equal(feature.canLeave(),false);release();await work;assert.equal(feature.canLeave(),true);
  const delayed=scope.delay(60000);const rejected=assert.rejects(delayed,{name:'AbortError'});
  await feature.unmount();await rejected;assert.equal(scope.signal.aborted,true);
  target.dispatchEvent(new Event('ping'));assert.equal(events,i+1);assert.equal(diagnostics().scopes,0);assert.equal(diagnostics().timers,0);assert.equal(diagnostics().urls,0);
 }
 assert.equal(disposals,20);assert.equal(drafts.get('test','r').state.text,'kept');
});
test('form snapshots use stable keys, not shifting indexes',()=>{
 globalThis.CSS={escape:s=>s};
 const a={id:'a',dataset:{},type:'text',value:'draft'},anon={id:'',dataset:{},value:'not stored'},dynamic={id:'',dataset:{draftKey:'record:note'},value:'note'};
 const root={querySelectorAll:()=>[a,anon,dynamic],querySelector:()=>a};const snapshot=readForms(root);assert.equal(snapshot.length,2);
 a.value='';dynamic.value='';restoreForms(root,snapshot);assert.equal(a.value,'draft');assert.equal(dynamic.value,'note');
});
test('API handles HTTP errors, timeout and caller abort',async()=>{
 const original=globalThis.fetch;
 try{
  globalThis.fetch=async()=>({ok:false,status:409,json:async()=>({error:'conflict'})});await assert.rejects(request('/test'),/conflict/);
  globalThis.fetch=async(path,{signal})=>new Promise((resolve,reject)=>{if(signal.aborted)return reject(signal.reason);signal.addEventListener('abort',()=>reject(signal.reason),{once:true});});
  await assert.rejects(request('/test',undefined,{timeout:5}),{name:'TimeoutError'});
  const controller=new AbortController();controller.abort();await assert.rejects(request('/test',undefined,{signal:controller.signal}),{name:'AbortError'});
 }finally{globalThis.fetch=original;}
});
test('shared runtime deduplicates refresh and removes subscribers on stop',async()=>{
 const original=globalThis.fetch;let complete,calls=0;
 globalThis.fetch=()=>{calls++;return new Promise(r=>complete=()=>r({ok:true,json:async()=>({bonsai:'OFF'})}));};
 const runtime=createRuntime(e=>assert.fail(e));let updates=0;const unsubscribe=runtime.subscribe(()=>updates++);
 try{runtime.start();const a=runtime.refresh(),b=runtime.refresh();assert.equal(calls,1);complete();await Promise.all([a,b]);assert.equal(updates,1);assert.equal(runtime.diagnostics().polling,1);unsubscribe();runtime.stop();assert.equal(runtime.diagnostics().subscribers,0);assert.equal(runtime.diagnostics().polling,0);}finally{runtime.stop();globalThis.fetch=original;}
});
