CREATE TABLE IF NOT EXISTS prompts(id TEXT PRIMARY KEY, title TEXT NOT NULL, type TEXT NOT NULL,
  model TEXT NOT NULL, text_encoders TEXT NOT NULL, prompt TEXT NOT NULL, negative_prompt TEXT NOT NULL,
  memo TEXT NOT NULL, tags TEXT NOT NULL, favorite INTEGER NOT NULL, reference TEXT,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL, version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS prompt_versions(id TEXT NOT NULL, version INTEGER NOT NULL,
  record TEXT NOT NULL, PRIMARY KEY(id,version));
CREATE INDEX IF NOT EXISTS prompts_updated ON prompts(favorite DESC,updated_at DESC);
