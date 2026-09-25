CREATE TABLE workflow_analyses(id TEXT PRIMARY KEY, workflow_id TEXT NOT NULL, workflow_hash TEXT NOT NULL, analysis_version INTEGER NOT NULL, created REAL NOT NULL, package_json TEXT NOT NULL);
CREATE INDEX workflow_analyses_history ON workflow_analyses(workflow_id,created DESC);
CREATE TABLE workflow_analysis_explanations(id TEXT PRIMARY KEY, analysis_id TEXT NOT NULL REFERENCES workflow_analyses(id), created REAL NOT NULL, question TEXT NOT NULL, explanation TEXT NOT NULL, model TEXT NOT NULL, context_json TEXT NOT NULL);
CREATE TABLE workflow_parameter_notes(analysis_id TEXT NOT NULL REFERENCES workflow_analyses(id), parameter_id TEXT NOT NULL, note TEXT NOT NULL, suggested TEXT NOT NULL, PRIMARY KEY(analysis_id,parameter_id));
