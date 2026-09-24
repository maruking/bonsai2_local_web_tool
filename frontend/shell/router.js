export function parseHash(hash) {
  const [path,query='']=hash.replace(/^#/,'').split('?');
  return {path:path||'/',recordId:new URLSearchParams(query).get('record')};
}
export function routeHash(feature, recordId) {
  return '#'+feature.page_route+(recordId?'?'+new URLSearchParams({record:recordId}):'');
}
export function createRouter(onRoute) {
  const listener=()=>onRoute(parseHash(location.hash),location.hash);
  addEventListener('hashchange',listener);
  return {start:listener,dispose:()=>removeEventListener('hashchange',listener)};
}
