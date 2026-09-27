CREATE TABLE prompt_dialect_conversions(
 id TEXT PRIMARY KEY, created REAL NOT NULL, source_type TEXT NOT NULL,
 media_type TEXT NOT NULL, dialect_id TEXT NOT NULL, dialect_version INTEGER NOT NULL,
 source_intent_json TEXT NOT NULL, relations_json TEXT NOT NULL,
 prompt TEXT NOT NULL, negative TEXT NOT NULL, avoid TEXT NOT NULL,
 user_edited INTEGER NOT NULL, notes TEXT NOT NULL DEFAULT '',
 prompt_id TEXT, model_id TEXT, character_id TEXT, tags_json TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX prompt_dialect_history ON prompt_dialect_conversions(created DESC,id DESC);
