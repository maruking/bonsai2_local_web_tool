import {createScope} from './lifecycle.js';
import {request} from '../shared/api.js';
export const assetURL=path=>'/'+path.replace(/^\//,'');
export async function loadFeature(feature, host, context, signal) {
  if(feature.frontend.mode!=='esm')throw Error('This feature has not migrated to the module contract.');
  const root=document.createElement('div');root.dataset.feature=feature.id;root.className='feature-view';root.inert=true;host.replaceChildren(root);
  const scope=createScope(), links=[];scope.root=root;
  const abort=()=>scope.dispose(root);signal.addEventListener('abort',abort,{once:true});
  let module;
  try {
    for(const path of feature.frontend.style||[]){const link=document.createElement('link');link.rel='stylesheet';link.href=assetURL(path);document.head.append(link);links.push(link);}
    const response=await fetch(assetURL(feature.frontend.template),{signal:scope.signal});
    if(!response.ok)throw Error(`Template HTTP ${response.status}`);
    // Only trusted, static templates from the backend allowlist; user values never enter this HTML.
    const template=document.createElement('template');template.innerHTML=await response.text();root.append(template.content.cloneNode(true));
    module=await import(assetURL(feature.frontend.entry));
    if(signal.aborted||scope.signal.aborted)throw new DOMException('Feature closed','AbortError');
    if(typeof module.mount!=='function'||typeof module.unmount!=='function')throw Error('Invalid Frontend Contract');
    const ctx={...context,root,scope,signal:scope.signal,featureMetadata:feature,
      api:(path,body,options={})=>request(path,body,{...options,signal:scope.signal})};
    await module.mount(ctx);
    return {root,scope,canLeave:()=>module.canLeave?.()??true,saveDraft:()=>module.saveDraft?.(),
      async unmount(){try{await module.unmount();}finally{signal.removeEventListener('abort',abort);scope.dispose(root);links.forEach(l=>l.remove());root.remove();}}};
  } catch(error) {
    try{await module?.unmount?.();}finally{signal.removeEventListener('abort',abort);scope.dispose(root);links.forEach(l=>l.remove());root.remove();}
    throw error;
  }
}
