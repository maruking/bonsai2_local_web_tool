export const createService=api=>({action:body=>api('/api/metadata_export',body),cancel:id=>api('/api/v1/jobs/'+id+'/cancel',{})});
