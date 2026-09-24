const counts=new Map();
export const requestCounts=()=>Object.fromEntries(counts);
// Transport only. Feature actions belong to each feature controller.
export async function request(path, body, {signal, timeout = 660000} = {}) {
  const key=path.split('?')[0];if(counts.size>500&&!counts.has(key))counts.delete(counts.keys().next().value);counts.set(key,(counts.get(key)||0)+1);
  const controller = new AbortController();
  const abort = () => controller.abort(signal?.reason);
  if (signal?.aborted) abort();
  signal?.addEventListener('abort', abort, {once: true});
  const timer = setTimeout(() => controller.abort(new DOMException('Request timeout', 'TimeoutError')), timeout);
  try {
    const response = await fetch(path, {method: body === undefined ? 'GET' : 'POST',
      headers: {'Content-Type': 'application/json'}, body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal});
    const data = await response.json();
    if (!response.ok) throw Error(data.error || `HTTP ${response.status}`);
    if (signal?.aborted) throw new DOMException('Feature closed', 'AbortError');
    return data;
  } finally { clearTimeout(timer); signal?.removeEventListener('abort', abort); }
}
