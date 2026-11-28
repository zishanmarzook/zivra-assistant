"""Explicit local imports and SQLite FTS5 passage retrieval."""
from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path
import re
import sqlite3
from dataclasses import dataclass
from .embeddings import Embedder, pack, unpack
from .extraction import extract


@dataclass(frozen=True)
class Hit:
    document: str
    number: int
    text: str
    score: float
    identifier: int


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
            if version in (0, 1):
                db.execute("""CREATE TABLE vector(doc INTEGER REFERENCES document(id) ON DELETE CASCADE,
                           number INTEGER, model TEXT, data BLOB, PRIMARY KEY(doc,number,model))""")
                db.execute("PRAGMA user_version=2")
            elif version != 2:
                raise ValueError("Unsupported knowledge database version.")
            yield db

    def import_file(self, path: Path, replace_id=None):
        if not path.is_file():
            raise ValueError("Choose a supported regular text file.")
        with path.open("rb") as stream:
            raw = stream.read(512 * 1024 + 1)
        if len(raw) > 512 * 1024:
            raise ValueError("Import limit is 512 KiB per file.")
        content = extract(path.suffix.lower(), raw)
        if len(content) > 512 * 1024:
            raise ValueError("Extracted text exceeds limit.")
        if not content.strip() or "\x00" in content:
            raise ValueError("No readable text was extracted, or the document contains binary data.")
        digest = sha256(raw).hexdigest()
        with self.database() as db:
            if replace_id is not None:
                if not db.execute("DELETE FROM document WHERE id=?", (replace_id,)).rowcount:
                    raise ValueError("Document was removed.")
                db.execute("DELETE FROM passage WHERE doc=?", (replace_id,))
            if db.execute("SELECT 1 FROM document WHERE digest=?", (digest,)).fetchone():
                raise ValueError("This content is already indexed.")
            if db.execute("SELECT count(*) FROM document").fetchone()[0] >= 64:
                raise ValueError("Library is full. Remove a document before importing.")
            doc = db.execute("INSERT INTO document(id,name,digest) VALUES(?,?,?)",
                             (replace_id, path.name, digest)).lastrowid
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

    def index_batch(self, doc: int, provider: Embedder):
        with self.database() as db:
            rows = db.execute("""SELECT p.number,p.text,d.digest FROM passage p JOIN document d ON d.id=p.doc
                        LEFT JOIN vector v ON v.doc=p.doc AND v.number=p.number AND v.model=?
                        WHERE p.doc=? AND v.doc IS NULL ORDER BY p.number LIMIT 12""", (provider.key, doc)).fetchall()
        if not rows:
            return 0
        vectors = provider.embed([row[1] for row in rows])
        if len(vectors) != len(rows):
            raise ValueError("Incomplete embedding batch.")
        with self.database() as db:
            if db.execute("SELECT digest FROM document WHERE id=?", (doc,)).fetchone() != (rows[0][2],):
                raise ValueError("Document changed during embedding.")
            if db.execute("SELECT count(*) FROM vector").fetchone()[0] + len(rows) > 4096:
                raise ValueError("Local vector index limit reached.")
            db.executemany("INSERT OR IGNORE INTO vector VALUES(?,?,?,?)",
                           ((doc, row[0], provider.key, pack(vector)) for row, vector in zip(rows, vectors)))
        return len(rows)

    def ranked(self, doc, query, limit=2, provider: Embedder | None = None):
        if not 1 <= limit <= 8:
            raise ValueError("Retrieval limit must be between 1 and 8.")
        words = re.findall(r"[^\W_]+", query[:512])[:24]
        if not words:
            return []
        match = " OR ".join(f'"{word}"' for word in words)
        query_vector = unpack(pack(provider.embed([query[:512]])[0])) if provider else ()
        with self.database() as db:
            lexical = db.execute("""SELECT doc,number FROM passage WHERE passage MATCH ?
                              AND (? IS NULL OR doc=?) ORDER BY rank,doc,number LIMIT 32""",
                                 (match, doc, doc)).fetchall()
            scores = {key: 1/(60+i) for i, key in enumerate(lexical, 1)}
            if provider:
                similarities = []
                for identifier, number, blob in db.execute("""SELECT doc,number,data FROM vector
                        WHERE model=? AND (? IS NULL OR doc=?)""", (provider.key, doc, doc)):
                    vector = unpack(blob)
                    if len(query_vector) != len(vector):
                        raise ValueError("Embedding dimension mismatch.")
                    cosine = sum(a*b for a, b in zip(query_vector, vector))
                    if cosine > 0:
                        similarities.append((cosine, (identifier, number)))
                for i, (_, key) in enumerate(sorted(similarities, reverse=True)[:32], 1):
                    scores[key] = scores.get(key, 0) + 1/(60+i)
            hits = []
            for (identifier, number), score in sorted(scores.items(), key=lambda row: -row[1])[:limit]:
                name, text = db.execute("""SELECT d.name,p.text FROM passage p JOIN document d ON d.id=p.doc
                                        WHERE p.doc=? AND p.number=?""", (identifier, number)).fetchone()
                hits.append(Hit(name, number, text, score, identifier))
            return hits
