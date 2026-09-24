// Feature-owned API mapping. Shared client remains transport-only.
export const createService=api=>({
  upload:body=>api('/api/images/upload',body),
  process:body=>api('/api/images/process',body),
  info:body=>api('/api/utilities/info',body),
  job:id=>api('/api/images/job/'+encodeURIComponent(id))
});
