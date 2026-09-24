export const createService=api=>({action:body=>api('/api/chat_archive_rag',body),job:id=>api('/api/v1/jobs/'+id)});
