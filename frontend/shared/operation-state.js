// Operation requirements come from manifests; backend readiness can refine them.
export function bindOperation(context,button,operation,resolve=()=>({})) {
  const update=state=>{
    const op={...context.featureMetadata.operations?.[operation],...resolve()};
    button.querySelector('[data-operation-badge]')?.remove();
    button.querySelector('.vram')?.remove();
    const badge=document.createElement('span');badge.dataset.operationBadge='';badge.className='vram';
    badge.textContent=op.vram==='required'?' [VRAM]':op.vram==='conditional'?' [VRAM*]':'';
    button.append(badge);
    const unavailable=op.available===false&&op.runtime!=='bonsai';
    button.dataset.runtimeUnavailable=String(unavailable);
    button.title=unavailable?(op.reason||'Runtime unavailable'):
      op.runtime==='bonsai'?(state?.bonsai==='ACTIVE'?'Bonsai ACTIVE':'Bonsai OFF · 実行時に自動ロード'):
      op.vram==='none'?'CPU · Bonsaiを起動しません':(op.reason||'Backendが実行時に利用可否を確認します');
    if(unavailable)button.setAttribute('aria-description',button.title);else button.removeAttribute('aria-description');
  };
  const unsubscribe=context.runtime.subscribe(update);context.scope.cleanup(unsubscribe);
  return ()=>update(context.runtime.state);
}
