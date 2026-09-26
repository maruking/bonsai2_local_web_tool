CREATE TABLE background_remove_runs (
 id TEXT PRIMARY KEY, source_asset_id TEXT NOT NULL REFERENCES assets(id),
 created REAL NOT NULL, updated REAL NOT NULL, version INTEGER NOT NULL DEFAULT 1,
 document_json TEXT NOT NULL
);
CREATE INDEX background_remove_recent ON background_remove_runs(created DESC);
