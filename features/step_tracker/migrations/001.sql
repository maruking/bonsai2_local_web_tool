CREATE TABLE development_projects(
 project_id TEXT PRIMARY KEY,name TEXT NOT NULL,description TEXT NOT NULL DEFAULT '',
 root_path TEXT NOT NULL,repository_type TEXT NOT NULL,repository_branch TEXT NOT NULL,
 status TEXT NOT NULL,definition_path TEXT NOT NULL,definition_hash TEXT NOT NULL,
 definition_json TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL
);
CREATE TABLE development_steps(
 project_id TEXT NOT NULL REFERENCES development_projects(project_id),step_id TEXT NOT NULL,
 title TEXT NOT NULL,status TEXT NOT NULL CHECK(status IN ('TODO','DOING','VERIFY','DONE','HOLD')),
 objective TEXT NOT NULL,definition_path TEXT NOT NULL,definition_version INTEGER NOT NULL,
 definition_hash TEXT NOT NULL,definition_json TEXT NOT NULL,
 branch TEXT NOT NULL,start_commit TEXT,result_commit TEXT,result_json TEXT,
 next_step TEXT,created_at TEXT NOT NULL,started_at TEXT,verified_at TEXT,completed_at TEXT,
 updated_at TEXT NOT NULL,PRIMARY KEY(project_id,step_id)
);
CREATE INDEX development_steps_project_status ON development_steps(project_id,status,updated_at);
