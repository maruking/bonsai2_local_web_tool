// Render the small Markdown subset using DOM text nodes, including literal HTML.
function inline(target, value) {
  for (const part of value.split(/(`[^`]+`|\*\*[^*]+\*\*)/)) {
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      const code = document.createElement('code');
      code.textContent = part.slice(1, -1);
      target.append(code);
    } else if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      const strong = document.createElement('strong');
      strong.textContent = part.slice(2, -2);
      target.append(strong);
    } else {
      target.append(part);
    }
  }
}

const listLine = /^\s*(?:([-+*])|(\d+)[.)])\s+(.+)$/;
const fence = /^\s*(`{3,}|~{3,})(.*)$/;
const heading = /^\s*(#{1,6})\s+(.+)$/;
const cells = line => line.trim().replace(/^\||\|$/g, '').split('|').map(cell => cell.trim());
const tableRule = line => line?.includes('|') && cells(line).every(cell => /^:?-{3,}:?$/.test(cell));

export function renderMarkdown(target, value, codeBlock) {
  const lines = value.replace(/\r\n?/g, '\n').split('\n');
  let i = 0;
  let paragraph = null;
  while (i < lines.length) {
    const line = lines[i++];
    const opening = line.match(fence);
    const title = line.match(heading);
    const item = line.match(listLine);
    if (opening) {
      const close = new RegExp('^\\s*' + opening[1][0] + '{' + opening[1].length + ',}\\s*$');
      const body = [];
      while (i < lines.length && !close.test(lines[i])) body.push(lines[i++]);
      if (i < lines.length) i++;
      target.append(codeBlock('', body.join('\n')));
    } else if (title) {
      const node = document.createElement('h' + Math.min(6, title[1].length + 2));
      inline(node, title[2]);
      target.append(node);
    } else if (item) {
      const list = document.createElement(item[2] ? 'ol' : 'ul');
      if (item[2]) list.start = Number(item[2]);
      let next = item;
      while (next && Boolean(next[2]) === Boolean(item[2])) {
        const child = document.createElement('li');
        inline(child, next[3]);
        list.append(child);
        next = lines[i]?.match(listLine);
        if (next && Boolean(next[2]) === Boolean(item[2])) i++;
      }
      target.append(list);
    } else if (line.includes('|') && tableRule(lines[i]) && cells(line).length === cells(lines[i]).length) {
      const table = document.createElement('table');
      const headers = cells(line);
      const addRow = (section, values, type) => {
        const row = section.insertRow();
        headers.forEach((_, index) => {
          const cell = document.createElement(type);
          if (type === 'th') cell.scope = 'col';
          inline(cell, values[index] || '');
          row.append(cell);
        });
      };
      addRow(table.createTHead(), headers, 'th');
      const body = table.createTBody();
      i++;
      while (i < lines.length && lines[i].includes('|') && cells(lines[i]).length === headers.length) {
        addRow(body, cells(lines[i++]), 'td');
      }
      const scroll = document.createElement('div');
      scroll.className = 'anima-chat-table';
      scroll.append(table);
      target.append(scroll);
    } else if (line.trim()) {
      if (!paragraph) {
        paragraph = document.createElement('p');
        target.append(paragraph);
      } else {
        paragraph.append(' ');
      }
      inline(paragraph, line.trim());
      continue;
    }
    paragraph = null;
  }
}
