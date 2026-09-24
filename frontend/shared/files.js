export function base64(file, signal) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    const abort = () => { reader.abort(); reject(new DOMException('Feature closed', 'AbortError')); };
    if (signal.aborted) return abort();
    signal.addEventListener('abort', abort, {once:true});
    reader.onload = () => resolve(reader.result.split(',')[1]);
    reader.onerror = () => reject(Error('ファイルを読み取れません。'));
    reader.onloadend = () => signal.removeEventListener('abort', abort);
    reader.readAsDataURL(file);
  });
}
export async function uploadSource(file, upload, signal) {
  if (!file) throw Error('画像・ファイルを選択してください。');
  if (file.size > 8388608) throw Error('ファイルは8 MiBまでです。');
  return upload({name:file.name, data:await base64(file, signal)});
}
