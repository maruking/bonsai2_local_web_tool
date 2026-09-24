export const createService=api=>({action:body=>api('/api/model_registry',body),job:id=>api('/api/v1/jobs/'+encodeURIComponent(id))});
