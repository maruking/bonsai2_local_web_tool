CREATE TABLE IF NOT EXISTS characters(id TEXT PRIMARY KEY,name TEXT NOT NULL,description TEXT NOT NULL,
  tags TEXT NOT NULL,notes TEXT NOT NULL,main_reference_id TEXT,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS character_attributes(id TEXT PRIMARY KEY,character_id TEXT NOT NULL,category TEXT NOT NULL,
  name TEXT NOT NULL,value TEXT NOT NULL,lock_state TEXT NOT NULL,confidence REAL,source TEXT NOT NULL,
  updated_at TEXT NOT NULL,FOREIGN KEY(character_id) REFERENCES characters(id));
CREATE INDEX IF NOT EXISTS character_attributes_owner ON character_attributes(character_id);
CREATE TABLE IF NOT EXISTS character_references(id TEXT PRIMARY KEY,character_id TEXT NOT NULL,type TEXT NOT NULL,
  view_angle TEXT NOT NULL,framing TEXT NOT NULL,body_coverage TEXT NOT NULL,expression TEXT NOT NULL,
  clothing TEXT NOT NULL,source_workflow TEXT NOT NULL,source_model TEXT NOT NULL,prompt TEXT NOT NULL,
  notes TEXT NOT NULL,filename TEXT NOT NULL,asset TEXT NOT NULL,width INTEGER NOT NULL,height INTEGER NOT NULL,
  dataset_include INTEGER NOT NULL,created_at TEXT NOT NULL,FOREIGN KEY(character_id) REFERENCES characters(id));
CREATE INDEX IF NOT EXISTS character_references_owner ON character_references(character_id);
CREATE TABLE IF NOT EXISTS character_methods(id TEXT PRIMARY KEY,character_id TEXT NOT NULL,name TEXT NOT NULL,
  kind TEXT NOT NULL,purpose TEXT NOT NULL,workflow TEXT NOT NULL,required_models TEXT NOT NULL,
  properties TEXT NOT NULL,availability TEXT NOT NULL,notes TEXT NOT NULL,
  FOREIGN KEY(character_id) REFERENCES characters(id));
CREATE TABLE IF NOT EXISTS character_dataset_items(id TEXT PRIMARY KEY,character_id TEXT NOT NULL,
  reference_id TEXT,source_type TEXT NOT NULL,asset TEXT NOT NULL,notes TEXT NOT NULL,
  FOREIGN KEY(character_id) REFERENCES characters(id));
CREATE TABLE IF NOT EXISTS character_analyses(id TEXT PRIMARY KEY,character_id TEXT NOT NULL,
  reference_id TEXT NOT NULL,candidates TEXT NOT NULL,raw_output TEXT NOT NULL,created_at TEXT NOT NULL,
  FOREIGN KEY(character_id) REFERENCES characters(id));
