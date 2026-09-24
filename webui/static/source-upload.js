// Shared upload transport. Validation/normalization/storage live in workbench.upload.
window.maruUpload = async file => {
  if (!file) throw Error('画像・ファイルを選択してください。');
  if (file.size > 8388608) throw Error('ファイルは8 MiBまでです。');
  const data = await new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(',')[1]);
    reader.onerror = () => reject(Error('ファイルを読み取れません。'));
    reader.readAsDataURL(file);
  });
  return api('/api/workbench/upload', {name: file.name, data});
};
