export async function copy(text) {
  if(navigator.clipboard?.writeText)return navigator.clipboard.writeText(text);
  // HTTP host aliases are not secure contexts. Keep the legacy copy fallback scoped and transient.
  const root=document.getElementById('dialog-root'),field=document.createElement('textarea');
  field.value=text;field.setAttribute('aria-label','Copy text');field.className='clipboard-fallback';
  const focused=document.activeElement;root.append(field);field.select();
  try{if(!document.execCommand('copy'))throw Error('テキストを選択してコピーしてください。');}
  finally{field.remove();focused?.focus();}
}
