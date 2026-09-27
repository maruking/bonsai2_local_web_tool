CREATE TABLE metadata_exports (
 id TEXT PRIMARY KEY, job_id TEXT, created REAL NOT NULL, completed REAL,
 preset TEXT NOT NULL, formats_json TEXT NOT NULL, fields_json TEXT NOT NULL,
 selection_json TEXT NOT NULL, options_json TEXT NOT NULL, output_dir TEXT NOT NULL,
 manifest_path TEXT, status TEXT NOT NULL, counts_json TEXT NOT NULL,
 warnings_json TEXT NOT NULL, notes TEXT NOT NULL, duration REAL
);
CREATE INDEX metadata_exports_created ON metadata_exports(created DESC);
