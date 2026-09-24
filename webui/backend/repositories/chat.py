"""Chat SQL behind an injected connection factory; existing schema unchanged."""
import json
from backend.core.config import DATA, RESULTS

class ChatRepository:
    def __init__(self, connect):
        self.connect = connect

    def initialize(self):
        DATA.mkdir(parents=True, exist_ok=True)
        RESULTS.mkdir(parents=True, exist_ok=True)
        with self.connect() as con:
            con.executescript('''
            CREATE TABLE IF NOT EXISTS chats (
              id TEXT PRIMARY KEY, title TEXT NOT NULL, preset TEXT NOT NULL,
              created_at TEXT NOT NULL DEFAULT (datetime('now')),
              updated_at TEXT NOT NULL DEFAULT (datetime('now'))
            );
            CREATE TABLE IF NOT EXISTS messages (
              id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
              role TEXT NOT NULL CHECK(role IN ('user','assistant')),
              content TEXT NOT NULL, meta_json TEXT NOT NULL DEFAULT '{}',
              created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );
            CREATE INDEX IF NOT EXISTS messages_chat_id ON messages(chat_id, id);
            ''')

    def get_chat(self, chat_id):
        with self.connect() as con:
            row = con.execute('SELECT * FROM chats WHERE id=?', (chat_id,)).fetchone()
            if not row:
                raise ValueError('Chat not found')
            messages = [dict(m) for m in con.execute('SELECT id,role,content,meta_json,created_at FROM messages WHERE chat_id=? ORDER BY id', (chat_id,))]
        for message in messages:
            message['meta'] = json.loads(message.pop('meta_json'))
        return dict(row) | {'messages': messages}

    def recent_messages(self, chat_id, cfg):
        with self.connect() as con:
            rows = list(con.execute('SELECT role,content FROM messages WHERE chat_id=? ORDER BY id DESC LIMIT ?',
                                    (chat_id, cfg['max_history_messages'])))
        selected, size = [], 0
        for row in rows:
            size += len(row['content'])
            if size > cfg['max_history_characters']:
                break
            selected.append({'role': row['role'], 'content': row['content']})
        selected = list(reversed(selected))
        while selected and selected[0]['role'] != 'user':
            selected.pop(0)
        return selected

    def save_message(self, chat_id, role, content, meta=None):
        with self.connect() as con:
            con.execute('INSERT INTO messages(chat_id,role,content,meta_json) VALUES(?,?,?,?)',
                        (chat_id, role, content, json.dumps(meta or {}, ensure_ascii=False)))
            if role == 'user':
                first = con.execute('SELECT COUNT(*) FROM messages WHERE chat_id=? AND role=?', (chat_id, 'user')).fetchone()[0]
                if first == 1:
                    con.execute('UPDATE chats SET title=? WHERE id=?', (content[:42].replace('\n', ' '), chat_id))
            con.execute("UPDATE chats SET updated_at=datetime('now') WHERE id=?", (chat_id,))

    def create(self, chat_id, preset):
        with self.connect() as con:
            con.execute('INSERT INTO chats(id,title,preset) VALUES(?,?,?)', (chat_id, '新しい会話', preset))
        return {'id': chat_id, 'title': '新しい会話', 'preset': preset}

    def list(self):
        with self.connect() as con:
            return [dict(r) for r in con.execute('SELECT * FROM chats ORDER BY updated_at DESC, rowid DESC')]

    def update_preset(self, chat_id, preset_id):
        with self.connect() as con:
            con.execute('UPDATE chats SET preset=? WHERE id=?', (preset_id, chat_id))
