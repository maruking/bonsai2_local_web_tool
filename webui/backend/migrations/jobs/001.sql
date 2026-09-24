CREATE TABLE jobs (
 id TEXT PRIMARY KEY, feature_id TEXT NOT NULL, operation_id TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('queued','running','succeeded','failed','cancel_requested','cancelled','interrupted')),
 created_at REAL NOT NULL, started_at REAL, finished_at REAL, progress REAL,
 message TEXT NOT NULL DEFAULT '', input_json TEXT NOT NULL, result_json TEXT NOT NULL DEFAULT '{}',
 error TEXT, cancel_requested INTEGER NOT NULL DEFAULT 0,
 resource_json TEXT NOT NULL, runtime_json TEXT NOT NULL, config_json TEXT NOT NULL,
 owner_process TEXT, heartbeat REAL, idempotency_key TEXT UNIQUE, input_hash TEXT NOT NULL,
 telemetry_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX jobs_queue ON jobs(status,created_at);
CREATE TABLE job_events (
 id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL REFERENCES jobs(id),
 created_at REAL NOT NULL, event TEXT NOT NULL, message TEXT NOT NULL
);
CREATE INDEX job_events_owner ON job_events(job_id,id);
CREATE TABLE job_outputs (
 job_id TEXT NOT NULL REFERENCES jobs(id), asset_id TEXT NOT NULL REFERENCES assets(id),
 role TEXT NOT NULL, PRIMARY KEY(job_id,asset_id)
);
