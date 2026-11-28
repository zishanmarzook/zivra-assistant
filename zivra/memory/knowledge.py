"""Explicit local imports and SQLite FTS5 passage retrieval."""
from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path
import re
import sqlite3


class Knowledge:
    def __init__(self, directory: Path):
        self.path = directory / "knowledge.sqlite3"

    @contextmanager
    def database(self):
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            version, = db.execute("PRAGMA user_version").fetchone()
            if version == 0:
                db.execute("CREATE TABLE document(id INTEGER PRIMARY KEY, name TEXT, digest TEXT UNIQUE)")
                db.execute("CREATE VIRTUAL TABLE passage USING fts5(text, doc UNINDEXED, number UNINDEXED)")
                db.execute("PRAGMA user_version=1")
            elif version != 1:
                raise ValueError("Unsupported knowledge database version.")
            yield db

    def import_file(self, path: Path):
        if path.suffix.lower() not in {".txt", ".md", ".csv", ".py", ".js", ".rs"} or not path.is_file():
            raise ValueError("Choose a supported regular text file.")
        with path.open("rb") as stream:
            raw = stream.read(512 * 1024 + 1)
        if len(raw) > 512 * 1024:
            raise ValueError("Import limit is 512 KiB per file.")
        content = raw.decode("utf-8-sig")
        if not content.strip() or "\x00" in content:
            raise ValueError("Choose a non-empty UTF-8 text file.")
        digest = sha256(raw).hexdigest()
        with self.database() as db:
            if db.execute("SELECT 1 FROM document WHERE digest=?", (digest,)).fetchone():
                raise ValueError("This content is already indexed.")
            if db.execute("SELECT count(*) FROM document").fetchone()[0] >= 64:
                raise ValueError("Library is full. Remove a document before importing.")
            doc = db.execute("INSERT INTO document(name,digest) VALUES(?,?)",
                             (path.name, digest)).lastrowid
            db.executemany("INSERT INTO passage(text,doc,number) VALUES(?,?,?)",
                           ((content[i:i+480], doc, n) for n, i in enumerate(range(0, len(content), 420), 1)))
        return doc

    def documents(self):
        with self.database() as db:
            return db.execute("SELECT id,name FROM document ORDER BY name,id").fetchall()

    def remove(self, doc: int):
        with self.database() as db:
            db.execute("DELETE FROM passage WHERE doc=?", (doc,))
            db.execute("DELETE FROM document WHERE id=?", (doc,))

    def search(self, doc: int, query: str):
        words = re.findall(r"[^\W_]+", query[:512], re.UNICODE)[:24]
        if not words:
            return []
        match = " OR ".join(f'"{word}"' for word in words)
        with self.database() as db:
            return db.execute("SELECT number,text FROM passage WHERE doc=? AND passage MATCH ? "
                              "ORDER BY rank, number LIMIT 2", (doc, match)).fetchall()
