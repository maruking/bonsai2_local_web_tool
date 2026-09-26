export const node=(tag,text='')=>{const n=document.createElement(tag);n.textContent=text;return n;};
export function paletteEditor(root,run,changed){
 root.replaceChildren();const edits=[],mappings=[];
 for(const e of run.palette){
  const a=node('article'),swatch=node('span'),targetSwatch=node('span');swatch.className=targetSwatch.className='cr-swatch';swatch.style.backgroundColor=e.hex;
  const input=(title,value,type='text')=>{const l=node('label',title),i=node('input');i.type=type;i.value=value;i.dataset.draftKey=e.palette_id+'-'+title;l.append(i);a.append(l);i.oninput=changed;return i;};
  a.append(node('h4',e.hex+' · '+e.name),swatch,targetSwatch,node('p',(e.pixel_ratio*100).toFixed(2)+'% · '+e.sample_count+' samples'+(e.background_candidate?' · BACKGROUND CANDIDATE':'')),node('pre','RGB '+e.rgb.join(', ')+'\nHSV '+e.hsv.join(', ')+'\nLab '+e.lab.join(', ')));
  const role=node('select');role.dataset.draftKey=e.palette_id+'-role';for(const v of ['PRIMARY','SECONDARY','ACCENT','BACKGROUND','UNKNOWN'])role.append(new Option(v,v));role.value=e.role;role.onchange=changed;const rl=node('label','Role');rl.append(role);a.append(rl);
  const name=input('Color name',e.name),notes=input('Color notes',e.notes),action=node('select');action.dataset.draftKey=e.palette_id+'-action';for(const v of ['ignore','change','preserve'])action.append(new Option(v,v));const al=node('label','Action');al.append(action);a.append(al);
  const saved=run.recipe?.mappings.find(m=>m.palette_id===e.palette_id);action.value=saved?.action||'ignore';const hex=input('Target HEX',saved?.target.hex||e.hex),picker=input('Target picker',hex.value,'color'),rgb=input('Target RGB',saved?.target.rgb.join(', ')||e.rgb.join(', '));
  const sync=()=>{if(/^#[0-9a-f]{6}$/i.test(hex.value)){rgb.setCustomValidity('');picker.value=hex.value;rgb.value=[1,3,5].map(i=>parseInt(hex.value.slice(i,i+2),16)).join(', ');targetSwatch.style.backgroundColor=hex.value;}};
  hex.oninput=()=>{sync();changed();};picker.oninput=()=>{hex.value=picker.value;sync();changed();};rgb.onchange=()=>{const parts=rgb.value.split(','),values=parts.map(x=>Number(x.trim()));if(values.length!==3||parts.some(x=>!x.trim())||values.some(x=>!Number.isInteger(x)||x<0||x>255)){rgb.setCustomValidity('RGB channels: 0–255');rgb.reportValidity();return;}rgb.setCustomValidity('');hex.value='#'+values.map(x=>x.toString(16).padStart(2,'0')).join('');sync();changed();};action.onchange=changed;sync();root.append(a);
  edits.push(()=>({palette_id:e.palette_id,role:role.value,name:name.value,notes:notes.value}));mappings.push(()=>{if(action.value==='change'&&!rgb.checkValidity())throw Error('Target RGBを0〜255で指定してください。');return {palette_id:e.palette_id,action:action.value,target:hex.value};});
 }
 return {edits:()=>edits.map(f=>f()),mappings:()=>mappings.map(f=>f()).filter(m=>m.action!=='ignore')};
}
