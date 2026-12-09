import {copy} from '/frontend/shared/clipboard.js';
import {createChatService} from './service.js';
import {renderMarkdown} from './markdown.js';

const date = value => new Date(value.replace(' ', 'T') + 'Z').toLocaleString('ja-JP');
const element = (tag, value) => {
  const node = document.createElement(tag);
  if (value !== undefined) node.textContent = value;
  return node;
};

export function setupChat(context, field, config) {
  const service = createChatService(context.api);
  const node = name => field('chat-' + name);
  const input = node('input'), list = node('list'), messages = node('messages');
  const search = node('search'), more = node('more'), error = node('error');
  const status = node('status');
  const llm = node('llm-model');
  for (const row of config.llm?.models || []) {
    if (row.available) llm.add(new Option(row.label, row.id));
  }
  llm.value = config.llm?.default_model || '';
  const checkpoint = node('checkpoint');
  for (const [id, profile] of Object.entries(config.profiles)) checkpoint.add(new Option(profile.label, id));
  function selectCheckpoint(id) {
    checkpoint.value = Object.hasOwn(config.profiles, id) ? id : config.default_checkpoint;
    node('profile-note').textContent = config.profiles[checkpoint.value].note || '';
  }
  checkpoint.onchange = () => selectCheckpoint(checkpoint.value);
  selectCheckpoint(config.default_checkpoint);
  let chat, pendingId, view = 'history', offset = 0, listVersion = 0, searchTimer;
  let editSource;
  let busy = false;

  node('toggle-sidebar').onclick = () => {
    const sidebar = node('sidebar');
    sidebar.hidden = !sidebar.hidden;
    node('toggle-sidebar').setAttribute('aria-expanded', String(!sidebar.hidden));
    node('toggle-sidebar').textContent = sidebar.hidden ? '履歴を表示' : '履歴を隠す';
  };

  function selectSource(message, alternative = false) {
    editSource = message ? {id: message.id, alternative} : undefined;
    node('edit-source').hidden = !message;
    node('edit-source-label').textContent = message
      ? (alternative ? '編集元に選んだ別案 · ' : '編集元に選んだ回答 · ') + date(message.created_at) : '';
    if (message) input.focus();
  }
  node('clear-source').onclick = () => selectSource(undefined);

  function showError(err) {
    error.textContent = err?.message || '';
    error.hidden = !err;
  }

  function codeBlock(label, value) {
    const box = element('section');
    box.className = 'anima-chat-code';
    const bar = element('div');
    const button = element('button', 'Copy');
    button.type = 'button';
    button.setAttribute('aria-label', label ? label + 'をコピー' : 'コードブロックをコピー');
    button.onclick = async () => {
      try {
        await copy(value);
        status.textContent = label ? label + 'をコピーしました。' : 'コードブロックをコピーしました。';
      } catch (err) { showError(err); }
    };
    bar.append(element('strong', label || 'コード'), button);
    const pre = element('pre');
    pre.append(element('code', value));
    box.append(bar, pre);
    return box;
  }

  function addPrompts(target, prompt) {
    target.append(codeBlock('Positive Prompt', prompt.positive), codeBlock('Negative Prompt', prompt.negative));
  }

  function addDictionary(target, meta) {
    if (!meta.dictionary_context && !meta.dictionary_checks) return;
    const details = element('details');
    details.append(element('summary', '辞書照合・参照候補'));
    const context = meta.dictionary_context;
    if (context) {
      details.append(element('p', `参照 ${context.evidence.length}件 / ${context.tokens} tokens · ${context.version || '辞書未構築'}`));
      details.append(element('p', context.evidence.map(row => `${row.tag} (${row.source})`).join(', ')));
      if(context.search)details.append(element('p',`AI検索 ${context.search.inference_requests}回 · 入力 ${context.search.usage.prompt_tokens} / 出力 ${context.search.usage.completion_tokens} tokens`));
      for(const row of context.evidence)if(row.definition)details.append(element('p',`${row.canonical||row.tag}: ${row.definition} (${row.definition_source})`));
    }
    for (const [label, checks] of Object.entries(meta.dictionary_checks || {})) {
      details.append(element('strong', label));
      const list = element('ul');
      for (const item of checks) list.append(element('li', `${item.text} · ${item.status}` +
        (item.sources ? ' · ' + [...new Set(item.sources.map(source => source.source))].join(', ') : '')));
      details.append(list);
    }
    target.append(details);
  }

  function addAlternative(target, prompt, message, index = 1, multiple = false) {
    if (!prompt) return;
    const group = element('section');
    group.setAttribute('aria-label', '別案');
    const label = multiple ? '別案 ' + index : '別案';
    group.append(element('h3', label + ' · 完全版'));
    addPrompts(group, prompt);
    if (message) {
      const select = element('button', label + 'を編集元にする');
      select.type = 'button';
      select.onclick = () => selectSource(message, index);
      group.append(select);
    }
    target.append(group);
  }

  function addAlternatives(target, message, selectable = false) {
    const options = message.meta.prompt_alternatives || (message.meta.prompt_alternative
      ? [{prompt: message.meta.prompt_alternative}] : []);
    options.forEach((item, index) => addAlternative(target, item.prompt, selectable ? message : undefined,
      index + 1, options.length > 1));
  }

  function addReferences(target, references = [], patterns = [], labels = []) {
    const label = index => labels[index] || String.fromCharCode(65 + index);
    if (patterns.length) {
      const cell = value => String(value || '').replace(/\|/g, '／').replace(/\s+/g, ' ').trim();
      const rows = patterns.map((item, index) => '| ' + label(index) + ': '
        + cell(item.name) + ' | ' + cell(item.effect) + ' | ' + cell(item.tags) + ' |');
      renderMarkdown(target, '| パターン | 意味・効果・用途 | タグ・英語表現の候補 |\n'
        + '| --- | --- | --- |\n' + rows.join('\n'), codeBlock);
    }
    references.forEach((value, index) => target.append(codeBlock('参考パターン ' + label(index)
      + ' · 部分Prompt', value)));
  }

  function renderDiff(diff) {
    const details = element('details');
    details.className = 'anima-chat-diff';
    details.append(element('summary', 'プロンプトの差分'));
    for (const [field, change] of Object.entries(diff)) {
      details.append(element('h3', field === 'positive' ? 'Positive Prompt' : 'Negative Prompt'));
      if (change.formatting_only) {
        details.append(element('p', 'タグ順序・空白のみ変更'));
        continue;
      }
      const list = element('ul');
      for (const value of change.added) list.append(element('li', '追加 · ' + value));
      for (const value of change.removed) list.append(element('li', '削除 · ' + value));
      for (const pair of change.prose) {
        const row = element('li', '自然文の変更');
        if (pair.before) row.append(element('div', '変更前 · ' + pair.before));
        if (pair.after) row.append(element('div', '変更後 · ' + pair.after));
        list.append(row);
      }
      details.append(list);
    }
    return details;
  }

  function renderChat() {
    messages.replaceChildren();
    const activePanel = node('active');
    const active = node('active-body');
    active.replaceChildren();
    activePanel.hidden = !chat?.active_prompt;
    if (activePanel.hidden) activePanel.open = false;
    if (chat?.active_prompt) {
      addPrompts(active, chat.active_prompt);
      if (chat.active_prompt.constraints) active.append(element('p', chat.active_prompt.constraints));
    }
    for (const message of chat?.messages || []) {
      const article = element('article');
      article.id = 'anima-chat-message-' + message.id;
      article.tabIndex = -1;
      article.className = 'anima-chat-message';
      article.dataset.role = message.role;
      const header = element('header');
      header.append(element('strong', message.role === 'user' ? 'あなた' : 'Bonsai'), element('small', date(message.created_at)));
      article.append(header);
      if (message.role === 'user') {
        const text = element('p', message.content);
        text.className = 'anima-chat-plain';
        article.append(text);
      } else {
        const star = element('button', message.meta.favorited_at ? '★' : '☆');
        star.type = 'button';
        star.setAttribute('aria-label', 'お気に入り');
        star.setAttribute('aria-pressed', String(Boolean(message.meta.favorited_at)));
        star.onclick = async () => {
          const updated = await run('お気に入りを更新中…', async () => {
            chat = await service.favorite(chat.id, message.id, !message.meta.favorited_at);
            renderChat();
            await refreshList();
            return true;
          });
          if (updated) field('chat-message-' + message.id)?.querySelector('[aria-pressed]')?.focus();
        };
        header.append(star);
        renderMarkdown(article, message.content, codeBlock);
        addReferences(article, message.meta.prompt_references, message.meta.prompt_patterns, message.meta.prompt_reference_labels);
        if (message.meta.llm_model_label) article.append(element('small', 'LLM: ' + message.meta.llm_model_label));
        addDictionary(article, message.meta);
        const prompt = message.meta.active_prompt || message.shown_prompt;
        if (prompt) {
          if (message.meta.active_prompt) article.append(element('h3', '推奨案 · 完全版'));
          addPrompts(article, prompt);
        }
        addAlternatives(article, message, true);
        if (message.prompt_diff && Object.keys(message.prompt_diff).length) {
          article.append(renderDiff(message.prompt_diff));
        }
        if (message.recoverable_prompt || (message.meta.active_prompt && message.id !== chat?.active_prompt?.message_id)) {
          const restore = element('button', 'このプロンプトを編集元にする');
          restore.type = 'button';
          restore.onclick = () => selectSource(message);
          article.append(restore);
        }
      }
      messages.append(article);
    }
  }

  function jump(messageId) {
    const target = messageId ? field('chat-message-' + messageId) : messages.lastElementChild;
    if (target) {
      if (messageId) target.focus({preventScroll: true});
      target.scrollIntoView({block: messageId ? 'center' : 'nearest'});
    }
  }

  function syncBusy() {
    for (const name of ['new', 'send']) node(name).disabled = busy;
    checkpoint.disabled = busy;
    llm.disabled = busy;
    input.readOnly = busy;
    list.inert = busy;
    messages.inert = busy;
  }

  async function run(label, action, feedback = status, reportError = showError) {
    if (busy) return;
    busy = true;
    syncBusy();
    showError(null);
    feedback.textContent = label;
    try {
      return await context.operation(action);
    } catch (err) {
      reportError(err);
    } finally {
      busy = false;
      syncBusy();
      if (feedback.textContent === label) feedback.textContent = '';
    }
  }

  function syncHistorySelection() {
    for (const row of list.children) {
      if (!row.dataset.historyId) continue;
      const selected = row.dataset.historyId === chat?.id;
      row.dataset.selected = String(selected);
      row.children[0].setAttribute('aria-current', String(selected));
    }
  }

  function clearConversation() {
    chat = undefined;
    pendingId = undefined;
    input.value = '';
    selectSource(undefined);
    renderChat();
    syncHistorySelection();
  }

  async function deleteHistory(item, row) {
    if (busy) return;
    if (!window.confirm(`「${item.title}」の会話を削除しますか？\n会話内のお気に入りも削除され、元に戻せません。`)) return;
    const feedback = node('history-status');
    feedback.dataset.error = 'false';
    const deleted = await run('会話を削除中…', async () => {
      await service.deleteChat(item.id);
      if (chat?.id === item.id) clearConversation();
      row.hidden = true;
      feedback.textContent = '会話を削除しました。';
      try {
        await refreshList();
      } catch (error) {
        feedback.dataset.error = 'true';
        feedback.textContent = '会話を削除しましたが、履歴一覧を更新できませんでした。' + error.message;
      }
      return true;
    }, feedback, error => {
      feedback.dataset.error = 'true';
      feedback.textContent = '履歴の削除を完了できませんでした。' + error.message;
    });
    if (deleted) node('new').focus();
  }

  async function refreshList(append = false) {
    const version = ++listVersion;
    const start = append ? offset : 0;
    const kind = view;
    const rows = await service.list(kind, search.value.trim(), start);
    if (context.scope.signal.aborted || version !== listVersion) return;
    if (!append) list.replaceChildren();
    for (const item of rows) {
      const row = element('li');
      const button = element('button', item.title);
      const favorite = kind === 'favorites';
      button.type = 'button';
      button.onclick = () => open(favorite ? item.chat_id : item.id, item.message_id);
      row.append(button, element('small', date(favorite ? item.favorited_at : item.updated_at)));
      if (favorite) {
        row.append(element('p', item.content.slice(0, 100)));
        addReferences(row, item.meta.prompt_references, item.meta.prompt_patterns, item.meta.prompt_reference_labels);
        addDictionary(row, item.meta);
        const prompt = item.meta.active_prompt || item.shown_prompt;
        if (item.meta.prompt_alternative) row.append(element('h3', '推奨案'));
        if (prompt) addPrompts(row, prompt);
        addAlternatives(row, item);
      } else {
        row.dataset.historyId = item.id;
        const remove = element('button', '\u{1F5D1}\uFE0E');
        remove.type = 'button';
        remove.className = 'anima-chat-delete';
        remove.title = '会話を削除';
        remove.setAttribute('aria-label', `${item.title}の会話を削除`);
        remove.onclick = () => deleteHistory(item, row);
        row.append(remove);
      }
      list.append(row);
    }
    if (!append && !rows.length) {
      const message = search.value.trim() ? '該当する項目はありません。'
        : kind === 'history' ? '保存された会話はまだありません。' : 'お気に入りはまだありません。';
      list.append(element('li', message));
    }
    offset = start + rows.length;
    more.hidden = rows.length < 50;
    syncHistorySelection();
  }

  async function open(id, messageId) {
    const opened = await run('会話を読み込み中…', async () => {
      const previous = chat?.id;
      chat = await service.open(id);
      pendingId = undefined;
      if (previous !== id) {
        if (previous) input.value = '';
        selectSource(undefined);
        selectCheckpoint(chat.checkpoint);
        const previousModel = [...chat.messages].reverse().find(message => message.meta.llm_model_id)?.meta.llm_model_id;
        if (config.llm?.models.some(row => row.available && row.id === previousModel)) llm.value = previousModel;
      }
      renderChat();
      syncHistorySelection();
      return true;
    });
    if (opened) jump(messageId);
  }

  for (const tab of ['history', 'favorites']) {
    node(tab).onclick = () => {
      view = tab;
      for (const key of ['history', 'favorites']) node(key).setAttribute('aria-pressed', String(view === key));
      refreshList().catch(showError);
    };
  }
  search.oninput = () => {
    if (searchTimer) context.scope.clearTimeout(searchTimer);
    searchTimer = context.scope.timeout(() => refreshList().catch(showError), 200);
  };
  more.onclick = () => refreshList(true).catch(showError);
  node('new').onclick = () => {
    const draft = chat?.messages?.length ? '' : input.value;
    clearConversation();
    input.value = draft;
    showError(null);
    status.textContent = '';
    input.focus();
  };
  node('form').onsubmit = event => {
    event.preventDefault();
    const content = input.value.trim();
    if (!content) return;
    return run('Bonsaiが回答を生成中…', async () => {
      if (!chat) {
        chat = await service.create();
        pendingId = undefined;
      }
      try {
        const response = await service.send(chat.id, content, editSource, checkpoint.value, node('dictionary').checked, llm.value);
        chat = response.chat;
        if (response.meta.active_prompt) selectSource(undefined);
        input.value = '';
        renderChat();
        jump();
        status.textContent = '回答を保存しました。';
        await refreshList();
      } finally {
        context.runtime.refresh();
      }
    });
  };
  renderChat();
  return {
    activate() {
      refreshList().catch(showError);
      if (pendingId && !chat) open(pendingId);
    },
    currentId: () => chat?.id || pendingId,
    currentModel: () => llm.value,
    restore: (id, model) => {
      pendingId = id;
      if (config.llm?.models.some(row => row.available && row.id === model)) llm.value = model;
    },
  };
}
