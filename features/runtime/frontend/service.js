export const createService=api=>({status:()=>api('/api/v1/runtime')});
