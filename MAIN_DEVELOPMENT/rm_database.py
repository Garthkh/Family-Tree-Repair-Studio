"""REV001: read-only RootsMagic database inspection."""
import sqlite3
from pathlib import Path
from sqlite_paths import sqlite_readonly_uri

def inspect_database(filename):
    path = Path(filename).resolve(strict=True)
    with sqlite3.connect(sqlite_readonly_uri(path), uri=True) as db:
        db.execute('PRAGMA query_only=ON')
        tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        if not {'PersonTable','FamilyTable','ChildTable','NameTable'}.issubset(tables):
            raise ValueError('Not a recognised RootsMagic database structure.')
        counts = {}
        for name in tables:
            quoted = '"' + name.replace('"','""') + '"'
            counts[name] = db.execute(f'SELECT count(*) FROM {quoted} NOT INDEXED').fetchone()[0]
        return counts
