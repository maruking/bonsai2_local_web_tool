CREATE TABLE character_clothing_states (
 id TEXT PRIMARY KEY, character_id TEXT NOT NULL REFERENCES characters(id),
 name TEXT NOT NULL, created REAL NOT NULL, snapshot_json TEXT NOT NULL
);
CREATE INDEX character_clothing_states_owner ON character_clothing_states(character_id,created DESC);
