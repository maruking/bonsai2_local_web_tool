// Feature-owned API mapping. Shared client remains transport-only.
export const createService=api=>({
  action:body=>api('/api/characters',body)
});
