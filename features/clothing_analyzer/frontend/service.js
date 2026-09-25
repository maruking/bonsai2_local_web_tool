export const createService=api=>({action:body=>api('/api/clothing_analyzer',body),cancel:id=>api('/api/v1/jobs/'+id+'/cancel',{})});
