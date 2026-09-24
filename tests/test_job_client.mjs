import test from 'node:test';
import assert from 'node:assert/strict';
import {jobClient} from '../frontend/shared/job-client.js';
import {createScope} from '../frontend/shell/lifecycle.js';
test('leaving cancels observation only; remount restores persisted Job and preserves delivered drafts',async()=>{
 const store=new Map();globalThis.localStorage={getItem:k=>store.get(k),setItem:(k,v)=>store.set(k,v)};
 let status='running',posts=0,results=0;
 const api=async(path,body)=>{if(body){posts++;assert.equal(body.idempotency_key.length,32);return {id:'persistent'};}return {id:'persistent',status,result:{output:'done'}};};
 const scope=createScope();const first=jobClient({scope,signal:scope.signal,api},'fixture',()=>{},()=>results++);
 await first.submit('slow',{});scope.dispose();status='succeeded';
 assert.equal(posts,1);assert.equal(results,0);
 const secondScope=createScope();const second=jobClient({scope:secondScope,signal:secondScope.signal,api},'fixture',()=>{},()=>results++);
 second.resume();await new Promise(r=>setTimeout(r,20));assert.equal(results,1);assert.equal(posts,1);secondScope.dispose();
 const thirdScope=createScope();const third=jobClient({scope:thirdScope,signal:thirdScope.signal,api,saved:{forms:[]}},'fixture',()=>{},()=>results++);
 third.resume();await new Promise(r=>setTimeout(r,20));assert.equal(results,1);thirdScope.dispose();
});
