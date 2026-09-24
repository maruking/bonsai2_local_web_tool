export const createService=api=>({action:body=>api('/api/workflow_library',body),job:id=>api('/api/v1/jobs/'+id)});
