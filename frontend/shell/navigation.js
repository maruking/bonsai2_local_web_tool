const sections=[['ai','01 AI'],['image_video','02 IMAGE / VIDEO'],['library','03 LIBRARY'],['comfyui','04 COMFYUI'],['system','05 SYSTEM']];
export function buildNavigation(root, features) {
  root.replaceChildren();
  for(const [id,label] of sections){
    const section=document.createElement('section'),heading=document.createElement('h2');heading.textContent=label;section.append(heading);
    for(const feature of features.filter(f=>f.section===id&&f.status!=='disabled').sort((a,b)=>a.order-b.order||a.id.localeCompare(b.id))){
      const link=document.createElement('a');link.href='#'+feature.page_route;link.dataset.featureId=feature.id;link.textContent=feature.name;
      if(feature.vram!=='none'){const badge=document.createElement('span');badge.className='vram';badge.textContent='[VRAM]';badge.title=feature.vram==='conditional'?'操作によりVRAMを使用':'VRAMを使用';link.append(' ',badge);}
      section.append(link);
    }
    root.append(section);
  }
}
export function selectNavigation(root, id) {
  for(const link of root.querySelectorAll('a[data-feature-id]')){
    link.classList.toggle('selected',link.dataset.featureId===id);
    if(link.dataset.featureId===id)link.setAttribute('aria-current','page');else link.removeAttribute('aria-current');
  }
}
