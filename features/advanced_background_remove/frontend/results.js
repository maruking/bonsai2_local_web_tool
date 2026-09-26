export const el=(tag,text='')=>{const n=document.createElement(tag);n.textContent=text;return n;};
const image=(asset,label,checker=false)=>{const f=el('figure'),im=el('img');im.src='/api/advanced_background_remove/asset/'+asset;im.alt=label;if(checker)f.className='br-checker';f.append(im,el('figcaption',label));return f;};

export function renderResults(root,run,save,openCharacter){
 root.replaceChildren();for(const r of run.results){const card=el('article'),comparison=el('div');comparison.className='br-comparison';comparison.append(image(run.source_asset_id,'Original'),image(r.output_asset_id,'Transparent PNG',true),image(r.mask_asset_id,'Alpha'),image(r.edge_asset_id,'Edge zoom',true));card.append(el('h4',r.backend_kind+' · '+r.backend_id+' · '+r.seconds+'s'+(r.preferred?' · PREFERRED':'')),comparison,el('p','Transparent '+(100*r.metrics.transparent_ratio).toFixed(1)+'% · Matte '+(100*r.metrics.matte_coverage_ratio).toFixed(1)+'% · edge proxy '+r.metrics.alpha_edge_roughness_proxy));
  const status=el('select');for(const v of ['UNREVIEWED','PASS','REVIEW','REJECT'])status.append(new Option(v,v));status.value=r.review_status;const sl=el('label','Review status');sl.append(status);
  const notes=el('textarea');notes.value=r.notes;notes.rows=3;const nl=el('label','Review notes: hair / silhouette / small objects / halo');nl.append(notes);
  const preferred=el('input');preferred.type='checkbox';preferred.checked=r.preferred;const pl=el('label','Preferred result');pl.prepend(preferred);
  const usage=el('select');for(const v of ['','clean reference','portrait cutout','full-body cutout','clothing-only asset'])usage.append(new Option(v||'No Character relation',v));usage.value=r.character_relation?.use||'';const ul=el('label','Associate output with selected Character');ul.append(usage);
  const button=el('button','Save Review / Preferred / Character relation');button.onclick=()=>save(r,status.value,notes.value,preferred.checked,usage.value);const open=el('button','Open in Character');open.disabled=!r.character_relation?.character_id;open.onclick=()=>openCharacter(r.character_relation.character_id);
  const copy=el('button','Copy Notes');copy.onclick=()=>navigator.clipboard.writeText(notes.value);const link=el('a','Open transparent PNG');link.href='/api/advanced_background_remove/asset/'+r.output_asset_id;link.target='_blank';card.append(sl,nl,pl,ul,button,open,copy,link);root.append(card);
 }
}
