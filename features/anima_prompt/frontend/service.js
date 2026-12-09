export function createService(api) {
  return {
    settings: () => api('/api/anima_prompt'),
    format: prompt => api('/api/anima_prompt/format', {prompt}),
    detect: (image, model) => api('/api/anima_prompt/detect', {image, model}),
    generate: payload => api('/api/anima_prompt', payload)
  };
}
export const createChatService = api => {
  const base = '/api/anima_prompt/chat';
  return {
    list: (view, query, offset) => api(base + (view === 'favorites' ? '/favorites' : '') +
      '?' + new URLSearchParams({q: query, offset})),
    create: () => api(base, {}),
    open: id => api(base + '/' + encodeURIComponent(id)),
    deleteChat: id => api(base + '/' + encodeURIComponent(id) + '/delete', {}),
    send: (id, content, source, checkpoint, dictionary_enabled = true, model_id) =>
      api(base + '/send', {chat_id: id, content, source_message_id: source?.id,
        source_alternative: source?.alternative ?? false, checkpoint, dictionary_enabled, ...(model_id ? {model_id} : {})}),
    favorite: (id, messageId, selected) => api(
      base + '/' + encodeURIComponent(id) + '/favorites/' + messageId, {selected}),
  };
};
