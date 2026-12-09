import {copy} from '/frontend/shared/clipboard.js';
import {defineFeature} from '/frontend/shell/lifecycle.js';
import {createService} from './service.js';
import {setupChat} from './chat.js';
import {setupDictionary, appendTags} from './dictionary.js';

export const {mount, unmount, canLeave, saveDraft} = defineFeature(async context => {
  const {root, scope, api} = context;
  const field = name => root.querySelector('#anima-' + name);
  const service = createService(api);
  const config = await service.settings();
  const llm = field('llm-model');
  for (const row of config.llm.models.filter(row => row.available)) llm.add(new Option(row.label, row.id));
  llm.value = config.llm.default_model;
  const chat = setupChat(context, field, config);
  const dictionary = setupDictionary(context, field, (target, tags) => {
    const input = target === 'creator' ? instruction : field('chat-input');
    if (target === 'creator') {switchMode('text');}
    input.value = appendTags(input.value, tags);
    input.dispatchEvent(new Event('input', {bubbles:true}));
    if (target === 'creator') instructions[mode] = input.value;
    switchWorkspace(target);input.focus();
  });
  let workspace = 'creator';
  function switchWorkspace(next) {
    workspace = next;
    for (const name of ['creator', 'chat', 'dictionary']) {
      field(name).hidden = workspace !== name;
      field(name + '-tab').setAttribute('aria-pressed', String(workspace === name));
    }
    if (workspace === 'chat') chat.activate();
    if (workspace === 'dictionary') dictionary.activate();
  }
  field('creator-tab').onclick = () => switchWorkspace('creator');
  field('chat-tab').onclick = () => switchWorkspace('chat');
  field('dictionary-tab').onclick = () => switchWorkspace('dictionary');
  const checkpoint = field('checkpoint'), format = field('format');
  const instruction = field('instruction'), preview = field('preview');
  const output = {positive: field('positive'), negative: field('negative')};
  const status = field('status'), drop = field('drop');
  const engine = field('engine'), model = field('model');
  const engineValue = () => engine.querySelector('input:checked').value;
  const presetButtons = [...root.querySelectorAll('[data-anima-preset]')];
  const general = field('general'), character = field('character');
  for (const [id, profile] of Object.entries(config.tagger.models)) {
    const note = id === 'eva02' ? '（Datasetと同じ）' : '';
    const option = new Option(profile.label + note + (profile.available ? '' : '（利用不可）'), id);
    option.disabled = !profile.available;
    model.add(option);
  }
  if (config.tagger.models[config.tagger.default_model]?.available) model.value = config.tagger.default_model;
  applyPreset(config.tagger.default_preset);
  for (const [value, profile] of Object.entries(config.profiles)) {
    checkpoint.add(new Option(profile.label, value));
  }
  checkpoint.value = config.default_checkpoint;
  let mode = 'text', image = '', selectedFile = null, fileRevision = 0, result = null, displayed = '';
  let drafts = {};
  let detection = null, accepted = new Set(), preferredFormat = 'hybrid';
  const instructions = {text: '', image: ''};

  function applyPreset(preset) {
    const thresholds = config.tagger.presets[preset];
    if (!thresholds) return;
    general.value = thresholds.general;
    character.value = thresholds.character;
    showThresholds();
  }

  function showThresholds() {
    field('general-value').value = general.valueAsNumber.toFixed(2);
    field('character-value').value = character.valueAsNumber.toFixed(2);
    for (const button of presetButtons) {
      const values = config.tagger.presets[button.dataset.animaPreset];
      button.setAttribute('aria-pressed', String(values.general === general.valueAsNumber &&
                                                 values.character === character.valueAsNumber));
    }
  }

  const usesWD = () => mode === 'image' && engineValue() !== 'bonsai';
  const onlyWD = () => usesWD() && engineValue() === 'wd14';
  const tagKey = row => row.kind + '/' + row.tag;

  function filteredScores() {
    const scores = detection?.scores || [];
    const thresholds = {general: general.valueAsNumber, character: character.valueAsNumber, series: general.valueAsNumber};
    const limits = {general: 60, character: 50, series: 50};
    return Object.keys(thresholds).flatMap(kind => scores
      .filter(row => row.kind === kind && row.confidence >= thresholds[kind])
      .sort((a, b) => b.confidence - a.confidence || a.tag.localeCompare(b.tag)).slice(0, limits[kind]));
  }

  function showDetection() {
    field('tag-review').hidden = !detection;
    field('wd-time').textContent = detection
      ? `WD14 · CPU推論 ${detection.inference_seconds.toFixed(2)} 秒 · 全体 ${detection.total_seconds.toFixed(2)} 秒` : '';
    const rows = filteredScores();
    const display = row => `${row.tag} · ${(row.confidence * 100).toFixed(2)}%`;
    field('general-tags').textContent = rows.filter(row => row.kind === 'general').map(display).join('、') || '該当なし';
    const identities = rows.filter(row => row.kind !== 'general');
    field('identity').replaceChildren(...identities.map(row => {
      const label = document.createElement('label');
      const check = document.createElement('input');
      check.type = 'checkbox';
      check.checked = accepted.has(tagKey(row));
      check.onchange = () => check.checked ? accepted.add(tagKey(row)) : accepted.delete(tagKey(row));
      label.append(check, ' ' + (row.kind === 'character' ? 'Character' : 'Copyright') + ' · ' + display(row));
      return label;
    }));
    if (!identities.length) field('identity').textContent = 'しきい値以上のCharacter / Copyright候補はありません。';
  }

  function clearDetection() {
    detection = null;
    accepted = new Set();
    showDetection();
  }

  function syncEngine() {
    field('resource').hidden = mode !== 'image';
    field('resource-value').value = {wd14: 'CPU', bonsai: 'GPU', hybrid: 'CPU + GPU'}[engineValue()];
    field('tagger').hidden = !usesWD();
    field('tagger').disabled = !usesWD();
    instruction.disabled = onlyWD();
    llm.disabled = onlyWD();
    field('input-hint').textContent = onlyWD()
      ? 'WD14 Onlyはタグ抽出のみです。変更指示と自然文はBonsaiを使う方式で利用できます。'
      : 'LoRAトリガーをそのまま出力するには、別行に「trigger: My_Trigger」と入力します。';
    format.disabled = onlyWD();
    format.value = onlyWD() ? 'tags' : preferredFormat;
    render();
  }

  function notice(text, error = false) {
    status.textContent = text;
    status.dataset.error = String(error);
  }

  function switchMode(next) {
    const formatting = next === 'format';
    field('formatter-form').hidden = !formatting;
    field('form').hidden = formatting;
    field('format-mode').setAttribute('aria-pressed', String(formatting));
    if (formatting) {
      field('result').hidden = true;
      for (const name of ['text-mode', 'image-mode']) field(name).setAttribute('aria-pressed', 'false');
      return;
    }
    if (next !== mode) {
      instructions[mode] = instruction.value;
      mode = next;
      instruction.value = instructions[mode];
      clearResult();
    }
    field('image-panel').hidden = mode !== 'image';
    field('text-mode').setAttribute('aria-pressed', String(mode === 'text'));
    field('image-mode').setAttribute('aria-pressed', String(mode === 'image'));
    field('input-label').textContent = mode === 'text' ? '画像の説明・制作指示' : '追加・変更指示（任意）';
    instruction.required = mode === 'text';
    instruction.placeholder = mode === 'text' ? '人物、衣装、ポーズ、背景などを日本語または英語で入力'
      : '例：衣装と髪型を維持し、背景だけ夜の城に変更する';
    syncEngine();
  }

  async function selectImage(file) {
    if (!file || scope.busy) return;
    const revision = ++fileRevision;
    clearDetection();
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
    if (!result || !field('formatter-form').hidden) return;
    if (displayed) drafts[displayed] = {positive: output.positive.value, negative: output.negative.value};
    const outputs = result.variants[checkpoint.value];
    const resultFormat = outputs[format.value] ? format.value : 'tags';
    displayed = checkpoint.value + '/' + resultFormat;
    const content = drafts[displayed] || outputs[resultFormat];
    Object.keys(output).forEach(key => { output[key].value = content[key]; });
    field('result').hidden = false;
    const selected = config.llm.models.find(row => row.id === result.llm_model_id);
    field('result-model').textContent = selected ? 'LLM: ' + selected.label : 'WD14 Only · CPU';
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
  field('format-mode').onclick = () => switchMode('format');
  const formatterInput = field('formatter-input'), formatterOutput = field('formatter-output');
  const formatterCopy = field('formatter-copy'), formatterStatus = field('formatter-status');
  field('formatter-form').onsubmit = event => {
    event.preventDefault();
    if (scope.busy) return;
    return context.operation(async () => {
      const submit = field('formatter-submit');
      submit.disabled = true;
      formatterStatus.textContent = '';
      try {
        const source = formatterInput.value;
        const {prompt} = await service.format(source);
        formatterOutput.value = prompt;
        formatterCopy.disabled = false;
        formatterStatus.textContent = prompt === source ? '入力の配置を保持しました。' : 'Promptを整形しました。';
      } catch (error) { formatterStatus.textContent = error.message; }
      finally { submit.disabled = false; }
    });
  };
  formatterCopy.onclick = async () => {
    try {
      await copy(formatterOutput.value);
      formatterStatus.textContent = '整形済みPromptをコピーしました。';
    } catch (error) { formatterStatus.textContent = error.message; }
  };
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
  checkpoint.onchange = render;
  format.onchange = () => { preferredFormat = format.value; render(); };
  function clearResult() {
    result = null;
    displayed = '';
    drafts = {};
    field('result').hidden = true;
  }
  engine.onchange = () => {
    clearResult();
    syncEngine();
  };
  model.onchange = clearDetection;
  for (const button of presetButtons) {
    button.onclick = () => { applyPreset(button.dataset.animaPreset); showDetection(); };
  }
  general.oninput = character.oninput = () => { showThresholds(); showDetection(); };
  async function detectTags() {
    if (detection) return;
    notice('WD14でタグを検出中…');
    detection = await service.detect(image, model.value);
    accepted = new Set();
    showDetection();
  }

  const operationControls = ['inputs', 'generate', 'text-mode', 'image-mode', 'format-mode'].map(field);
  function runOperation(action) {
    return context.operation(async () => {
      operationControls.forEach(control => { control.disabled = true; });
      llm.disabled = true;
      try { await action(); }
      catch (error) { notice(error.message, true); }
      finally { operationControls.forEach(control => { control.disabled = false; }); llm.disabled = onlyWD(); }
    });
  }

  field('detect').onclick = async () => {
    if (scope.busy) return;
    if (!image || !model.value) { notice('画像と利用可能なWD14モデルを選んでください。', true); return; }
    return runOperation(async () => {
      await detectTags();
      notice('タグ候補を表示しました。採用したい候補があれば選んでから Generate を押してください。');
    });
  };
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
    if (usesWD() && !model.value) { notice('利用可能なWD14モデルを選んでください。', true); return; }
    const wd = usesWD();
    const cpu = onlyWD();
    const payload = {mode, instruction: cpu ? '' : instruction.value};
    if (!cpu) payload.model_id = llm.value;
    if (mode === 'image') {
      payload.engine = engineValue();
      if (!cpu) payload.image = image;
    }
    return runOperation(async () => {
      if (wd) {
        await detectTags();
        payload.wd14_tags = filteredScores().map(({tag, kind, confidence}) =>
          ({tag, kind, confidence: Math.round(confidence * 10000) / 10000,
            accepted: kind === 'general' || accepted.has(kind + '/' + tag)}));
      }
      notice(cpu ? 'WD14タグを整形中…' : `${llm.selectedOptions[0]?.textContent || llm.value}で生成中…`);
      try {
        result = await service.generate(payload);
        displayed = '';
        drafts = {};
        render();
        renderUncertainties();
        notice(cpu ? 'タグの整形が完了しました。' : `生成完了 · Bonsai推論 ${result.inference_seconds.toFixed(2)} 秒`);
      } finally {
        if (!cpu) context.runtime.refresh();
      }
    });
  };
  switchMode('text');
  render();
  return {
    snapshot() {
      instructions[mode] = instruction.value;
      if (displayed) drafts[displayed] = {positive: output.positive.value, negative: output.negative.value};
      return {mode, instructions, selectedFile, result, drafts, detection, accepted: [...accepted], preferredFormat,
        workspace, llmModel: llm.value, chatModel: chat.currentModel(), chatId: chat.currentId(),
        formatter: {open: !field('formatter-form').hidden, input: formatterInput.value, output: formatterOutput.value}};
    },
    async restore(saved) {
      if (config.llm.models.some(row => row.available && row.id === saved.llmModel)) llm.value = saved.llmModel;
      switchMode(saved.mode);
      Object.assign(instructions, saved.instructions);
      result = saved.result;
      drafts = saved.drafts;
      if (saved.selectedFile) await selectImage(saved.selectedFile);
      detection = saved.detection ?? null;
      accepted = new Set(saved.accepted ?? []);
      preferredFormat = saved.preferredFormat ?? 'hybrid';
      chat.restore(saved.chatId, saved.chatModel);
      switchWorkspace(saved.workspace ?? 'creator');
      if (saved.formatter) {
        formatterInput.value = saved.formatter.input;
        formatterOutput.value = saved.formatter.output;
        formatterCopy.disabled = !formatterOutput.value;
        if (saved.formatter.open) switchMode('format');
      }
    },
    afterRestore() {
      syncEngine();
      showThresholds();
      showDetection();
      if (result) renderUncertainties();
    }
  };
});
