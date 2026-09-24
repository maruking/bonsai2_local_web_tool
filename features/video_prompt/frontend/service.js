// Feature-owned API mapping. Shared client remains transport-only.
export const createService=api=>({
  action:body=>api('/api/video-prompt',body),
  library:body=>api('/api/library',body),
  jobs:body=>api('/api/workbench/jobs',body),
  characters:body=>api('/api/characters',body),
  job:id=>api('/api/workbench/jobs/'+encodeURIComponent(id)),
  upload:body=>api('/api/workbench/upload',body)
});
