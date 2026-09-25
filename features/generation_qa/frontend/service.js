export const createService=api=>({action:body=>api('/api/generation_qa',body),cancel:id=>api('/api/v1/jobs/'+id+'/cancel',{})});
