"""Chat SQL behind an injected connection factory; existing schema unchanged."""
import json
from backend.core.config import DATA, RESULTS

ANIMA_PRESET = 'anima_prompt_chat'
ANIMA_REFERENCE_CONTEXT_LABEL = '\n\nReference examples:\n'

class ChatRepository:
    def __init__(self, connect, *, anima=False):
        self.connect = connect
        self.anima = anima
        self.scope = 'c.preset = ?' if anima else 'c.preset <> ?'

    def initialize(self):
        # Central startup diagnostic is performed by composition.
        DATA.mkdir(parents=True, exist_ok=True)
        RESULTS.mkdir(parents=True, exist_ok=True)

    def get_chat(self, chat_id):
        with self.connect() as con:
            row = con.execute(f'SELECT c.* FROM chats c WHERE c.id=? AND {self.scope}',
                              (chat_id, ANIMA_PRESET)).fetchone()
            if not row:
                raise ValueError('Chat not found')
            messages = [dict(m) for m in con.execute('SELECT id,role,content,meta_json,created_at FROM messages WHERE chat_id=? ORDER BY id', (chat_id,))]
        for message in messages:
            message['meta'] = json.loads(message.pop('meta_json'))
        return dict(row) | {'messages': messages}

    def recent_messages(self, chat_id, cfg):
        with self.connect() as con:
            rows = list(con.execute('SELECT role,content,meta_json FROM messages WHERE chat_id=? ORDER BY id DESC LIMIT ?',
                                    (chat_id, cfg['max_history_messages'])))
        selected, size = [], 0
        for row in rows:
            content = row['content']
            if self.anima and row['role'] == 'assistant':
                meta = json.loads(row['meta_json'])
                references = meta.get('prompt_references')
                if references:
                    patterns = meta.get('prompt_patterns')
                    labels = meta.get('prompt_reference_labels', [])
                    content += ANIMA_REFERENCE_CONTEXT_LABEL + (
                        json.dumps([dict(label=labels[index] if index < len(labels) else chr(65 + index), **item)
                                    for index, item in enumerate(patterns)], ensure_ascii=False) if patterns else
                        json.dumps([{'label': label, 'prompt': prompt} for label, prompt in zip(labels, references)],
                                   ensure_ascii=False) if labels else '\n\n'.join(references))
                alternatives = [item['prompt'] for item in meta.get('prompt_alternatives', [])]
                if not alternatives and meta.get('prompt_alternative'):
                    alternatives = [meta['prompt_alternative']]
                if alternatives:
                    content += '\n\nPrevious complete alternatives (not the Current Active Prompt):\n'
                    content += json.dumps(alternatives, ensure_ascii=False)
            size += len(content)
            if size > cfg['max_history_characters']:
                break
            selected.append({'role': row['role'], 'content': content})
        selected = list(reversed(selected))
        while selected and selected[0]['role'] != 'user':
            selected.pop(0)
        return selected

    def save_message(self, chat_id, role, content, meta=None):
        with self.connect() as con:
            self._save_message(con, chat_id, role, content, meta)

    def _save_message(self, con, chat_id, role, content, meta=None):
        con.execute('INSERT INTO messages(chat_id,role,content,meta_json) VALUES(?,?,?,?)',
                    (chat_id, role, content, json.dumps(meta or {}, ensure_ascii=False)))
        if role == 'user':
            first = con.execute('SELECT COUNT(*) FROM messages WHERE chat_id=? AND role=?', (chat_id, 'user')).fetchone()[0]
            if first == 1:
                con.execute('UPDATE chats SET title=? WHERE id=?', (content[:42].replace('\n', ' '), chat_id))
        con.execute("UPDATE chats SET updated_at=datetime('now') WHERE id=?", (chat_id,))

    def save_turn(self, chat_id, question, answer, meta):
        with self.connect() as con:
            self._save_message(con, chat_id, 'user', question)
            self._save_message(con, chat_id, 'assistant', answer, meta)

    def create(self, chat_id, preset):
        with self.connect() as con:
            con.execute('INSERT INTO chats(id,title,preset) VALUES(?,?,?)', (chat_id, '新しい会話', preset))
        return {'id': chat_id, 'title': '新しい会話', 'preset': preset}

    def delete_anima_chat(self, chat_id):
        with self.connect() as con:
            deleted = con.execute('DELETE FROM chats WHERE id=? AND preset=?', (chat_id, ANIMA_PRESET))
            if not deleted.rowcount:
                raise ValueError('会話が見つかりません。')

    def list(self, limit=50, offset=0, query=''):
        search, params = '', []
        populated = """AND EXISTS (SELECT 1 FROM messages m
            WHERE m.chat_id=c.id AND m.role='assistant')""" if self.anima else ''
        if query:
            search = """AND (instr(lower(c.title), ?) OR EXISTS (
                SELECT 1 FROM messages m WHERE m.chat_id=c.id AND (
                instr(lower(m.content), ?) OR instr(lower(m.meta_json), ?))))"""
            params = [query.lower()] * 3
        with self.connect() as con:
            return [dict(r) for r in con.execute(f'''SELECT c.* FROM chats c WHERE {self.scope} {populated} {search}
                    ORDER BY c.updated_at DESC, c.rowid DESC LIMIT ? OFFSET ?''',
                    (ANIMA_PRESET, *params, min(200, max(1, int(limit))), max(0, int(offset))))]

    def favorites(self, query, offset):
        query = query.lower()
        with self.connect() as con:
            rows = con.execute(f"""SELECT m.id AS message_id, m.chat_id, c.title, m.content, m.created_at,
                m.meta_json, json_extract(m.meta_json, '$.favorited_at') AS favorited_at,
                CASE WHEN json_extract(m.meta_json, '$.shown_prompt_alternative') > 1
                    THEN json_extract(p.meta_json, '$.prompt_alternatives[' ||
                        (json_extract(m.meta_json, '$.shown_prompt_alternative') - 1) || '].prompt')
                    WHEN json_extract(m.meta_json, '$.shown_prompt_alternative')
                    THEN json_extract(p.meta_json, '$.prompt_alternative')
                    ELSE json_extract(p.meta_json, '$.active_prompt') END AS shown_prompt,
                CASE WHEN p.id IS NOT NULL AND json_extract(p.meta_json, '$.active_prompt') IS NULL
                    THEN p.content END AS legacy_source
                FROM messages m JOIN chats c ON c.id=m.chat_id
                LEFT JOIN messages p ON p.chat_id=m.chat_id
                    AND p.id=json_extract(m.meta_json, '$.shown_prompt_message_id')
                WHERE {self.scope} AND m.role='assistant' AND favorited_at IS NOT NULL
                AND (?='' OR instr(lower(c.title), ?) OR instr(lower(m.content), ?)
                     OR instr(lower(m.meta_json), ?) OR instr(lower(COALESCE(shown_prompt, legacy_source)), ?)
                     OR instr(lower(COALESCE((
                         SELECT u.content FROM messages u WHERE u.chat_id=m.chat_id
                         AND u.role='user' AND u.id<m.id ORDER BY u.id DESC LIMIT 1), '')), ?))
                ORDER BY favorited_at DESC, m.id DESC LIMIT 50 OFFSET ?""",
                (ANIMA_PRESET, query, query, query, query, query, query, offset))
            output = []
            for row in rows:
                item = dict(row)
                item['meta'] = json.loads(item.pop('meta_json'))
                if item['shown_prompt']:
                    item['shown_prompt'] = json.loads(item['shown_prompt'])
                output.append(item)
            return output

    def set_favorite(self, chat_id, message_id, selected):
        expression = """json_set(meta_json, '$.favorited_at',
            COALESCE(json_extract(meta_json, '$.favorited_at'), datetime('now')))""" if selected else (
            "json_remove(meta_json, '$.favorited_at')")
        with self.connect() as con:
            updated = con.execute(f"""UPDATE messages SET meta_json={expression}
                WHERE id=? AND chat_id=? AND role='assistant'
                AND EXISTS (SELECT 1 FROM chats c WHERE c.id=messages.chat_id AND {self.scope})""",
                (message_id, chat_id, ANIMA_PRESET))
            if not updated.rowcount:
                raise ValueError('回答が見つかりません。')

    def update_preset(self, chat_id, preset_id):
        with self.connect() as con:
            con.execute('UPDATE chats SET preset=? WHERE id=?', (preset_id, chat_id))

    def index_page(self,limit=50,offset=0):
        with self.connect() as con:
            chats=[dict(r) for r in con.execute(f'SELECT c.* FROM chats c WHERE {self.scope} ORDER BY c.id LIMIT ? OFFSET ?',
                                               (ANIMA_PRESET,min(50,limit),offset))]
            for c in chats:
                pieces=[];size=0
                for m in con.execute('SELECT role,content FROM messages WHERE chat_id=? ORDER BY id',(c['id'],)):
                    size+=len(m['content'])
                    if size>2000000:raise ValueError('Internal Chat exceeds index source size limit')
                    pieces.append('## '+m['role'].title()+'\n'+m['content'])
                c['text']='\n\n'.join(pieces)
            return chats
