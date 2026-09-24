// Feature-owned API mapping. Shared client remains transport-only.
export const createService=api=>({
  jobs:body=>api('/api/workbench/jobs',body),
  action:body=>api('/api/workbench/action',body),
  info:body=>api('/api/workbench/info',body),
  library:body=>api('/api/library',body),
  job:id=>api('/api/workbench/jobs/'+encodeURIComponent(id)),
  upload:body=>api('/api/workbench/upload',body)
});
