export const createService=api=>({search:body=>api('/api/global_search',body),providers:()=>api('/api/global_search/providers')});
