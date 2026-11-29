export function createService(api) {
  return {
    settings: () => api('/api/anima_prompt'),
    detect: (image, model) => api('/api/anima_prompt/detect', {image, model}),
    generate: payload => api('/api/anima_prompt', payload)
  };
}
