export const createService=api=>({action:body=>api('/api/prompt_dialects',body)});
