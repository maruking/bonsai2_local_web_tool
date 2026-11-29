import {copy} from '/frontend/shared/clipboard.js';
import {defineFeature} from '/frontend/shell/lifecycle.js';

export const {mount, unmount, canLeave, saveDraft} = defineFeature(async context => {
  const {root, scope, api} = context;
  const field = name => root.querySelector('#anima-' + name);
  const config = await api('/api/anima_prompt');
  const checkpoint = field('checkpoint'), format = field('format');
  const instruction = field('instruction'), preview = field('preview');
  const output = {positive: field('positive'), negative: field('negative')};
  const status = field('status'), drop = field('drop');
  for (const [value, profile] of Object.entries(config.profiles)) {
    checkpoint.add(new Option(profile.label, value));
  }
  checkpoint.value = config.default_checkpoint;
  let mode = 'text', image = '', selectedFile = null, fileRevision = 0, result = null, displayed = '';
  let drafts = {};
  const instructions = {text: '', image: ''};

  function notice(text, error = false) {
    status.textContent = text;
    status.dataset.error = String(error);
  }

  function switchMode(next) {
    if (next !== mode) {
      instructions[mode] = instruction.value;
      mode = next;
      instruction.value = instructions[mode];
    }
    field('image-panel').hidden = mode !== 'image';
    field('text-mode').setAttribute('aria-pressed', String(mode === 'text'));
    field('image-mode').setAttribute('aria-pressed', String(mode === 'image'));
    field('input-label').textContent = mode === 'text' ? '画像の説明・制作指示' : '追加・変更指示（任意）';
    instruction.required = mode === 'text';
    instruction.placeholder = mode === 'text' ? '人物、衣装、ポーズ、背景などを日本語または英語で入力'
      : '例：衣装と髪型を維持し、背景だけ夜の城に変更する';
  }

  async function selectImage(file) {
    if (!file || scope.busy) return;
    const revision = ++fileRevision;
    image = '';
    selectedFile = null;
    preview.hidden = true;
    preview.removeAttribute('src');
    field('filename').textContent = '';
    if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type) || !file.size || file.size > 8 * 1024 * 1024) {
      notice('PNG / JPEG / WebPの画像を8 MiB以内で選んでください。', true);
      return;
    }
    try {
      const data = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = () => reject(reader.error);
        reader.readAsDataURL(file);
      });
      if (revision !== fileRevision || scope.signal.aborted) return;
      preview.src = data;
      await preview.decode();
      if (revision !== fileRevision || scope.signal.aborted) return;
      preview.hidden = false;
      image = data.slice(data.indexOf(',') + 1);
      selectedFile = file;
      field('filename').textContent = file.name;
      notice('');
    } catch {
      if (revision === fileRevision) notice('画像を読み込めませんでした。', true);
    }
  }

  function render() {
    const profile = config.profiles[checkpoint.value];
    field('profile-note').textContent = profile.note || (checkpoint.value === config.default_checkpoint ? config.checkpoint_evidence : '');
    if (!result) return;
    if (displayed) drafts[displayed] = {positive: output.positive.value, negative: output.negative.value};
    displayed = checkpoint.value + '/' + format.value;
    const content = drafts[displayed] || result.variants[checkpoint.value][format.value];
    Object.keys(output).forEach(key => { output[key].value = content[key]; });
    field('result').hidden = false;
  }

  function renderUncertainties() {
    const list = field('uncertainty-list');
    list.replaceChildren(...result.result.uncertainties.map(text => {
      const item = document.createElement('li');
      item.textContent = text;
      return item;
    }));
    field('uncertainties').hidden = !list.children.length;
  }

  field('text-mode').onclick = () => switchMode('text');
  field('image-mode').onclick = () => switchMode('image');
  field('file').onchange = event => {
    selectImage(event.target.files[0]);
    event.target.value = '';
  };
  drop.ondragover = event => { event.preventDefault(); drop.dataset.dragging = 'true'; };
  drop.ondragleave = () => { delete drop.dataset.dragging; };
  drop.ondrop = event => {
    event.preventDefault();
    delete drop.dataset.dragging;
    selectImage(event.dataTransfer.files[0]);
  };
  checkpoint.onchange = format.onchange = render;
  for (const key of Object.keys(output)) {
    field('copy-' + key).onclick = async () => {
      try {
        if (output[key].value) {
          await copy(output[key].value);
          notice((key === 'positive' ? 'Positive' : 'Negative') + ' Promptをコピーしました。');
        }
      } catch (error) { notice(error.message, true); }
    };
  }
  field('form').onsubmit = event => {
    event.preventDefault();
    if (scope.busy) return;
    if (mode === 'image' && !image) { notice('参照画像を選んでください。', true); return; }
    const payload = {mode, instruction: instruction.value};
    if (mode === 'image') payload.image = image;
    const controls = ['generate', 'inputs', 'text-mode', 'image-mode'].map(field);
    return context.operation(async () => {
      controls.forEach(control => { control.disabled = true; });
      notice('Bonsai 2.5で生成中…');
      try {
        result = await api('/api/anima_prompt', payload);
        displayed = '';
        drafts = {};
        render();
        renderUncertainties();
        notice(`生成完了 · 推論 ${result.inference_seconds.toFixed(2)} 秒`);
      } catch (error) {
        const message = error.message.includes('External GPU usage detected')
          ? '外部GPU利用を検出しました。ComfyUIなどの処理を終了してから再試行してください。'
          : error.message;
        notice(message, true);
      }
      finally {
        controls.forEach(control => { control.disabled = false; });
        context.runtime.refresh();
      }
    });
  };
  switchMode('text');
  render();
  return {
    snapshot() {
      instructions[mode] = instruction.value;
      if (displayed) drafts[displayed] = {positive: output.positive.value, negative: output.negative.value};
      return {mode, instructions, selectedFile, result, drafts};
    },
    async restore(saved) {
      switchMode(saved.mode);
      Object.assign(instructions, saved.instructions);
      result = saved.result;
      drafts = saved.drafts;
      if (saved.selectedFile) await selectImage(saved.selectedFile);
    },
    afterRestore() {
      render();
      if (result) renderUncertainties();
    }
  };
});
