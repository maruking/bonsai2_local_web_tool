"""Workbench SQLite policy. Reads never open write transactions implicitly."""
from contextlib import contextmanager, closing
from pathlib import Path
import sqlite3

class DatabaseFactory:
    def __init__(self, path): self.path=Path(path)
    @contextmanager
    def connect(self):
        con=sqlite3.connect(self.path, timeout=20)
        con.row_factory=sqlite3.Row
        con.execute('PRAGMA foreign_keys=ON')
        con.execute('PRAGMA busy_timeout=20000')
        try:
            with con: yield con
        finally: con.close()
    @contextmanager
    def transaction(self):
        with self.connect() as con:
            con.execute('BEGIN IMMEDIATE')
            yield con
    def inspect(self):
        with self.connect() as con:
            return {'foreign_keys':[tuple(r) for r in con.execute('PRAGMA foreign_key_check')],
                    'integrity':[r[0] for r in con.execute('PRAGMA integrity_check')],
                    'user_version':con.execute('PRAGMA user_version').fetchone()[0]}
    def backup(self, target):
        target=Path(target);target.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as con, closing(sqlite3.connect(target)) as dest: con.backup(dest)
        return target
    def migration_state(self):
        with self.connect() as con:
            if not con.execute("SELECT 1 FROM sqlite_master WHERE name='schema_migrations'").fetchone(): return []
            return [dict(r) for r in con.execute('SELECT * FROM schema_migrations ORDER BY owner,revision')]
