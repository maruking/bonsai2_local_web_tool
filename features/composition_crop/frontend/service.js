export const createService=api=>({action:body=>api('/api/composition_crop',body),cancel:id=>api('/api/v1/jobs/'+id+'/cancel',{})});
