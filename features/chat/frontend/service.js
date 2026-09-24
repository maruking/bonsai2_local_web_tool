// Feature-owned API mapping. Shared client remains transport-only.
export const createService=api=>({
  page:offset=>api('/api/chats?limit=50&offset='+offset),
  chats:body=>api('/api/chats',body),
  send:body=>api('/api/chat',body),
  presets:body=>api('/api/presets',body),
  chat:id=>api('/api/chats/'+encodeURIComponent(id))
});
