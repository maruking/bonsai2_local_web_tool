CREATE TABLE assets (
 id TEXT PRIMARY KEY, root_id TEXT NOT NULL, relative_path TEXT NOT NULL,
 sha256 TEXT NOT NULL, mime TEXT NOT NULL, width INTEGER, height INTEGER,
 created_at TEXT NOT NULL, source TEXT NOT NULL, role TEXT NOT NULL,
 kind TEXT NOT NULL CHECK(kind IN ('original','derived')), status TEXT NOT NULL CHECK(status IN ('pending','ready','failed')),
 error TEXT NOT NULL DEFAULT '', UNIQUE(root_id,relative_path)
);
CREATE TABLE asset_relations (
 parent_id TEXT NOT NULL REFERENCES assets(id), child_id TEXT NOT NULL REFERENCES assets(id),
 relation TEXT NOT NULL, PRIMARY KEY(parent_id,child_id,relation)
);
CREATE INDEX assets_status ON assets(status,created_at);
