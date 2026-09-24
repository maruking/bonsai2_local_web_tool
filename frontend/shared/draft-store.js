export class DraftStore {
  #drafts = new Map();
  key(featureId, recordId) { return JSON.stringify([featureId, recordId || 'new']); }
  get(featureId, recordId) { return this.#drafts.get(this.key(featureId, recordId)); }
  set(featureId, recordId, value) { this.#drafts.set(this.key(featureId, recordId), structuredClone(value)); }
  clear(featureId, recordId) { this.#drafts.delete(this.key(featureId, recordId)); }
}

export function readForms(root) {
  return [...root.querySelectorAll('input,select,textarea,details')]
    .filter(node=>node.id || node.dataset.draftKey)
    .map(node=>({id:node.id,key:node.dataset.draftKey,
      value:node.type==='file'?null:node.value, files:node.type==='file'?[...node.files]:null,
      checked:node.checked,open:node.open}));
}
export function restoreForms(root, fields=[]) {
  for(const field of fields){
    const node=field.id?root.querySelector('#'+CSS.escape(field.id)):
      [...root.querySelectorAll('[data-draft-key]')].find(n=>n.dataset.draftKey===field.key);
    if(!node)continue;
    if(node.type==='file') { const transfer=new DataTransfer();for(const file of field.files||[])transfer.items.add(file);node.files=transfer.files; }
    else if(field.value!=null)node.value=field.value;
    if(field.checked!==undefined)node.checked=field.checked;
    if(field.open!==undefined)node.open=field.open;
  }
}
