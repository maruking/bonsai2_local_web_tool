import {readForms, restoreForms} from '../shared/draft-store.js';

const active = new Set();
export function diagnostics() {
  return {scopes:active.size, timers:[...active].reduce((n,s)=>n+s.timers.size,0),
    propertyHandlers:[...active].reduce((n,s)=>n+[...s.root?.querySelectorAll('*')||[]].reduce((k,node)=>k+['onclick','onchange','oninput','onsubmit','onkeydown','ondragover','ondragleave','ondrop','onpointerdown','onpointermove','onpointerup','onpointercancel','onload'].filter(key=>typeof node[key]==='function').length,0),0), urls:[...active].reduce((n,s)=>n+s.urls.size,0), listeners:[...active].reduce((n,s)=>n+s.listeners,0)};
}
export function createScope() {
  const controller = new AbortController(), timers = new Map(), urls = new Set(), cleanups = [];
  const scope = {signal:controller.signal, timers, urls, listeners:0, busy:0,
    on(target, event, callback) {
      target.addEventListener(event, callback, {signal:controller.signal}); scope.listeners++;
    },
    cleanup(fn) { cleanups.push(fn); },
    timeout(fn, ms) { const id=setTimeout(()=>{timers.delete(id);if(!controller.signal.aborted)fn();},ms);timers.set(id,null);return id; },
    clearTimeout(id) { clearTimeout(id);timers.delete(id); },
    delay(ms) { return new Promise((resolve,reject)=>{
      if(controller.signal.aborted)return reject(new DOMException('Feature closed','AbortError'));
      const id=setTimeout(()=>{timers.delete(id);resolve();},ms);timers.set(id,reject);
    }); },
    objectURL(blob) { const url=URL.createObjectURL(blob);urls.add(url);return url; },
    revokeURL(url) { URL.revokeObjectURL(url);urls.delete(url); },
    async operation(fn) { scope.busy++; try { return await fn(); } finally { scope.busy--; } },
    dispose(root) {
      controller.abort();
      for(const [id,reject] of timers){clearTimeout(id);reject?.(new DOMException('Feature closed','AbortError'));}
      timers.clear();for(const url of urls)URL.revokeObjectURL(url);urls.clear();
      for(const cleanup of cleanups.splice(0))cleanup();
      for(const node of root?.querySelectorAll('*')||[]){
        for(const key of ['onclick','onchange','oninput','onsubmit','onkeydown','ondragover','ondragleave','ondrop','onpointerdown','onpointermove','onpointerup','onpointercancel','onload'])node[key]=null;
        if(node.tagName==='VIDEO'){node.pause();node.removeAttribute('src');node.load();}
        if(node.tagName==='DIALOG'&&node.open)node.close();
      }
      active.delete(scope);
    }
  };
  active.add(scope); return scope;
}

// Transitional controller adapter: reused view logic, scoped resources, serializable drafts.
export function defineFeature(setup) {
  let instance;
  async function mount(context) {
    const scope = context.scope;
    const saved = context.drafts.get(context.featureMetadata.id, context.recordId);
    const local = {...context, operation:scope.operation, saved, scope};
    local.adoptRecord=recordId=>{if(recordId===local.recordId)return;local.drafts.clear(local.featureMetadata.id,local.recordId);local.recordId=recordId;context.replaceRecord(local.featureMetadata.id,recordId);};
    instance = {context:local, hooks:null};
    const hooks = await setup(local) || {};
    if(scope.signal.aborted)throw new DOMException('Feature closed','AbortError');
    instance.hooks = hooks;
    if(saved){await hooks.restore?.(saved.state);restoreForms(context.root,saved.forms);hooks.afterRestore?.();}
    if(hooks.runtime){scope.cleanup(context.runtime.subscribe(hooks.runtime));}
    return {canLeave, saveDraft, unmount};
  }
  function canLeave() { return !instance?.context.scope.busy && (instance?.hooks?.canLeave?.() ?? true); }
  function saveDraft() {
    if(!instance?.hooks)return;
    const {context,hooks}=instance;
    context.drafts.set(context.featureMetadata.id,context.recordId,{state:hooks.snapshot?.()||{},forms:readForms(context.root)});
  }
  async function unmount() {
    if(!instance)return; const {context,hooks}=instance;
    try { saveDraft();await hooks?.dispose?.(); } finally {context.scope.dispose(context.root);instance=null;}
  }
  return {mount,unmount,canLeave,saveDraft};
}
