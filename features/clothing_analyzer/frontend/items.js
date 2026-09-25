export const node=(tag,text='')=>{const n=document.createElement(tag);n.textContent=text;return n;};
export function field(parent,title,value='',options=null){const l=node('label',title),n=node(options?'select':title.endsWith('_instruction')||title==='notes'?'textarea':'input');if(options)for(const v of options)n.append(new Option(v,v));if(n.tagName==='TEXTAREA')n.rows=3;n.value=value??'';l.append(n);parent.append(l);return n;}
export function itemEditor(parent,items,config,onRemove){
 parent.replaceChildren();const readers=[];
 for(const item of items){
  const card=node('article'),fields={};card.append(node('h4',(item.name||item.category)+' · '+item.source),node('p','Item ID: '+item.item_id+' · 素材は外観に基づく説明です。AI推定: appearance-based estimate'));
  for(const key of ['category','name','color','secondary_color','accent_color','material','pattern','decoration','body_regions','condition','notes']){
   const value=Array.isArray(item[key])?item[key].join(', '):item[key];fields[key]=field(card,key,value,key==='category'?config.categories:null);fields[key].dataset.draftKey=item.item_id+':'+key;
  }
  const details=node('details');details.append(node('summary','形状・重なり順・編集準備'));
  for(const key of ['position','layer_order','texture','shape','length','fit','coverage','accessories','confidence','target_color','edit_instruction','mask_instruction','preserve_instruction']){fields[key]=field(details,key,Array.isArray(item[key])?item[key].join(', '):item[key]);fields[key].dataset.draftKey=item.item_id+':'+key;}
  fields.recolorable=field(details,'recolorable',String(item.recolorable??'unknown'),['unknown','true','false']);fields.recolorable.dataset.draftKey=item.item_id+':recolorable';
  details.append(node('p','bbox: null / mask_asset_id: null / segment_status: NOT_CONFIGURED。ここでは文章のみ準備します。'));card.append(details);
  const remove=node('button','Remove item');remove.type='button';remove.onclick=()=>onRemove(item.item_id);card.append(remove);parent.append(card);
  readers.push(()=>{const r={...item};for(const [k,n] of Object.entries(fields)){let value=n.value.trim();if(['body_regions','coverage','decoration','accessories'].includes(k))value=value.split(',').map(x=>x.trim()).filter(Boolean);else if(['layer_order','confidence'].includes(k))value=value===''?null:Number(value);else if(k==='recolorable')value=value==='unknown'?'unknown':value==='true';else value=value||null;r[k]=value;}return r;});
 }
 return ()=>readers.map(fn=>fn());
}
