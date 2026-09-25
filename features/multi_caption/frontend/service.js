export const createService=api=>({action:body=>api('/api/multi_caption',body),cancel:id=>api('/api/v1/jobs/'+id+'/cancel',{})});
