import {request} from './api.js';
export function createRuntime(onError) {
  let state = null, stopped = true, timer = null, pending = null, controller;
  const subscribers = new Set();
  function publish() { for (const callback of subscribers) callback(state); }
  async function refresh() {
    if (stopped) return state;
    if (pending) return pending;
    clearTimeout(timer); controller = new AbortController();
    pending = request('/api/status', undefined, {signal:controller.signal, timeout:12000})
      .then(value => { state = value; publish(); return value; })
      .catch(error => { if (error.name !== 'AbortError') onError(error.message); })
      .finally(() => { pending = null; if (!stopped) timer = setTimeout(refresh, 5000); });
    return pending;
  }
  return {get state() { return state; }, refresh,
    start() { if (stopped) { stopped = false; refresh(); } },
    stop() { stopped = true; clearTimeout(timer); controller?.abort(); subscribers.clear(); },
    subscribe(callback) { subscribers.add(callback); if (state) callback(state); return () => subscribers.delete(callback); },
    diagnostics() { return {subscribers:subscribers.size, polling:stopped ? 0 : 1, pending:pending ? 1 : 0}; }
  };
}
