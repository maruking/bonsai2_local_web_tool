ALTER TABLE development_projects ADD COLUMN remote_name TEXT NOT NULL DEFAULT '';
ALTER TABLE development_projects ADD COLUMN remote_url TEXT NOT NULL DEFAULT '';
ALTER TABLE development_projects ADD COLUMN agents_template TEXT NOT NULL DEFAULT '';
ALTER TABLE development_projects ADD COLUMN template_version INTEGER;
ALTER TABLE development_projects ADD COLUMN installed_version INTEGER;
ALTER TABLE development_projects ADD COLUMN agents_output_path TEXT NOT NULL DEFAULT 'AGENTS.md';
ALTER TABLE development_projects ADD COLUMN agents_installed_hash TEXT;
ALTER TABLE development_projects ADD COLUMN context_path TEXT NOT NULL DEFAULT 'PROJECT_CONTEXT.md';
