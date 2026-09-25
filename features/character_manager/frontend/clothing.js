export function clothingStates(context,parent,service,character){
 const el=(tag,text='')=>{const n=document.createElement(tag);n.textContent=text;return n;};
 const section=el('section');section.append(el('h4','Clothing States'));parent.append(section);let offset=0;
 async function load(){const rows=await service.action({action:'clothing-states',character_id:character.id,offset});if(context.signal.aborted)return;section.replaceChildren(el('h4','Clothing States'));if(!rows.length)section.append(el('p','保存済みStateなし。Analyze Clothingから衣装を整理できます。'));for(const s of rows){const d=el('details');d.append(el('summary',s.name+' · '+s.items.length+' items'),el('pre',JSON.stringify(s,null,2)));const b=el('button','Open Clothing Analysis');b.type='button';b.onclick=()=>context.navigate('clothing_analyzer',s.analysis_id);d.append(b);section.append(d);}for(const [title,delta,disabled] of [['Previous States',-25,!offset],['Next States',25,rows.length<25]]){const b=el('button',title);b.type='button';b.disabled=disabled;b.onclick=()=>context.operation(async()=>{offset=Math.max(0,offset+delta);await load();}).catch(e=>section.append(el('p',e.message)));section.append(b);}}
 return load();
}
