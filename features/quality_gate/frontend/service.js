export const createService = api => ({action: body => api('/api/quality_gate', body)});
