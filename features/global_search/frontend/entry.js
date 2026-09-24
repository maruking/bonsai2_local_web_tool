import {defineFeature} from '/frontend/shell/lifecycle.js';
import {createService} from './service.js';
export const {mount,unmount,canLeave,saveDraft}=defineFeature(async context=>{
 const $=id=>context.root.querySelector('#'+id),service=createService(context.api);
 const text=(tag,value)=>{const n=document.createElement(tag);n.textContent=value;return n;};
 async function search(provider,offset=0){try{
  const value=await service.search({query:$('query').value,filters:{date_from:$('date-from').value,date_to:$('date-to').value},providers:provider?[provider]:undefined,limit:25,offset});$('results').replaceChildren();
  for(const [name,group] of Object.entries(value.groups)){
   $('results').append(text('h3',name));if(group.error)$('results').append(text('p',group.error));
   for(const result of group.items){const row=text('article',''),open=text('button',result.title);open.onclick=()=>context.navigate(result.navigation_target.feature_id,result.navigation_target.record_id);row.append(open,text('p',result.snippet),text('small',result.source_type+' · '+result.score_type));$('results').append(row);}
   for(const [label,next] of [['Previous',Math.max(0,offset-25)],['Next',group.next_offset]]){const button=text('button',label+' · '+name);button.disabled=label==='Previous'?offset===0:next==null;button.onclick=()=>search(name,next);$('results').append(button);}
  }$('notice').textContent='Providerごとの順位です。異なるscoreは比較しません。';
 }catch(e){$('notice').textContent=e.message;}}
 $('search-form').onsubmit=e=>{e.preventDefault();search($('provider').value)};
 for(const name of await service.providers())$('provider').append(new Option(name,name));
 return {};
});
