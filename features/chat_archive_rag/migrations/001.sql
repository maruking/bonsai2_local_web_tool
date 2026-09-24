CREATE TABLE knowledge_sources(id TEXT PRIMARY KEY,source_type TEXT NOT NULL,locator TEXT NOT NULL UNIQUE,filename TEXT NOT NULL,title TEXT NOT NULL,collection TEXT NOT NULL,date TEXT,metadata_json TEXT NOT NULL,content_hash TEXT NOT NULL,status TEXT NOT NULL,mtime REAL,size INTEGER,version INTEGER NOT NULL DEFAULT 0,error TEXT,updated_at REAL NOT NULL);
CREATE INDEX knowledge_sources_status ON knowledge_sources(status,source_type,collection);
CREATE INDEX knowledge_sources_hash ON knowledge_sources(content_hash);
CREATE TABLE knowledge_chunks(id TEXT PRIMARY KEY,source_id TEXT NOT NULL REFERENCES knowledge_sources(id),heading TEXT NOT NULL,position INTEGER NOT NULL,text TEXT NOT NULL,hash TEXT NOT NULL,length INTEGER NOT NULL,token_estimate INTEGER NOT NULL,version INTEGER NOT NULL);
CREATE INDEX knowledge_chunks_source ON knowledge_chunks(source_id,position);
CREATE VIRTUAL TABLE knowledge_fts USING fts5(chunk_id UNINDEXED,text,heading,tokenize='unicode61');
CREATE TABLE knowledge_index_state(id TEXT PRIMARY KEY,value_json TEXT NOT NULL);
