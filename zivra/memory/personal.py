"""User-approved records and conversation checkpoints, isolated from command history."""
from contextlib import closing, contextmanager
from dataclasses import dataclass
import json
from pathlib import Path
import re
import sqlite3
from tempfile import NamedTemporaryFile

CATEGORIES = ("Preference", "Fact", "Project", "Learning objective", "Task", "Note", "Conversation")
SECRET = re.compile(r"(?i)(?:password|passwd|secret|token|api[ _-]?key|authorization)\s*(?:is\b|[:=])|-----BEGIN [A-Z ]*PRIVATE KEY|\b(?:sk-|gh[pousr]_|github_pat_|AKIA)[A-Za-z0-9_-]{10,}|\bBearer\s+\S+")
LIMIT = 200


@dataclass(frozen=True)
class Record:
    category: str
    title: str
    body: str
    tags: str = ""

    def validate(self):
        if self.category not in CATEGORIES:
            raise ValueError("Unknown memory category.")
        for value, limit in ((self.title, 100), (self.body, 120000), (self.tags, 200)):
            if not isinstance(value, str) or len(value) > limit or "\0" in value:
                raise ValueError("Invalid memory field or size.")
            if SECRET.search(value):
                raise ValueError("Possible credential detected. Remove it before saving.")
        if not self.title.strip() or not self.body.strip():
            raise ValueError("Title and content are required.")
        if self.category == "Conversation":
            turns = json.loads(self.body)
            if not isinstance(turns, list) or not 1 <= len(turns) <= 32:
                raise ValueError("Invalid conversation.")
            for pair in turns:
                if not isinstance(pair, list) or len(pair) != 2 or not all(isinstance(s, str) for s in pair):
                    raise ValueError("Invalid conversation turn.")
                if any(SECRET.search(s) for s in pair):
                    raise ValueError("Remove credentials before saving.")
        elif len(self.body) > 4000:
            raise ValueError("Notes are limited to 4000 characters.")


class PersonalMemory:
    def __init__(self, directory: Path):
        self.path = directory / "memory.sqlite3"

    @contextmanager
    def database(self):
        with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            version, = db.execute("PRAGMA user_version").fetchone()
            if version == 0:
                db.execute("CREATE TABLE consent(enabled INTEGER NOT NULL)")
                db.execute("INSERT INTO consent VALUES (0)")
                db.execute("""CREATE TABLE record(id INTEGER PRIMARY KEY, category TEXT, title TEXT,
                           body TEXT, tags TEXT, fingerprint TEXT UNIQUE, created TEXT DEFAULT CURRENT_TIMESTAMP,
                           updated TEXT DEFAULT CURRENT_TIMESTAMP)""")
                db.execute("PRAGMA user_version=1")
            elif version != 1:
                raise ValueError("Unsupported memory database version.")
            yield db

    def state(self):
        with self.database() as db:
            return bool(db.execute("SELECT enabled FROM consent").fetchone()[0])

    def enable(self, enabled: bool):
        with self.database() as db:
            db.execute("UPDATE consent SET enabled=?", (bool(enabled),))

    @staticmethod
    def require(db):
        if not db.execute("SELECT enabled FROM consent").fetchone()[0]:
            raise PermissionError("Enable personal memory first.")

    def save(self, records: list[Record], identifier=None):
        if not 1 <= len(records) <= LIMIT or (identifier is not None and len(records) != 1):
            raise ValueError("Invalid number of records.")
        with self.database() as db:
            self.require(db)
            count, = db.execute("SELECT count(*) FROM record").fetchone()
            if identifier is None and count + len(records) > LIMIT:
                raise ValueError("Memory limit reached.")
            for record in records:
                record.validate()
                fields = (record.category, record.title.strip(), record.body.strip(), record.tags.strip(),
                          " ".join(record.body.casefold().split()))
                try:
                    if identifier is None:
                        db.execute("INSERT INTO record(category,title,body,tags,fingerprint) VALUES(?,?,?,?,?)", fields)
                    elif not db.execute("""UPDATE record SET category=?,title=?,body=?,tags=?,fingerprint=?,
                            updated=CURRENT_TIMESTAMP WHERE id=?""", fields + (identifier,)).rowcount:
                        raise ValueError("Record has been removed.")
                except sqlite3.IntegrityError as error:
                    raise ValueError("This memory is already saved.") from error

            # Every valid store must fit in a single re-importable export.
            self._archive(db)

    @staticmethod
    def _archive(db):
        rows = db.execute("SELECT category,title,body,tags FROM record ORDER BY id")
        data = json.dumps({"version": 1, "records": [vars(Record(*r)) for r in rows]},
                          ensure_ascii=False).encode("utf-8")
        if len(data) > 4_000_000:
            raise ValueError("Memory archive exceeds the 4 MB storage limit.")
        return data

    def records(self, query=""):
        with self.database() as db:
            self.require(db)
            rows = db.execute("SELECT id,category,title,body,tags FROM record ORDER BY updated DESC,id DESC")
            terms = set(re.findall(r"\w+", query.casefold()))
            ranked = []
            for identifier, category, title, body, tags in rows:
                text = " ".join((category, title, body, tags)).casefold()
                score = len(terms.intersection(re.findall(r"\w+", text)))
                if not terms or score:
                    ranked.append((score, identifier, Record(category, title, body, tags)))
            ranked.sort(key=lambda entry: -entry[0])
            return [(identifier, record) for _, identifier, record in ranked]

    def remove(self, identifier):
        with self.database() as db:
            self.require(db)
            db.execute("DELETE FROM record WHERE id=?", (identifier,))

    def reset(self):
        with self.database() as db:
            db.execute("DELETE FROM record")
            db.execute("UPDATE consent SET enabled=0")

    def import_data(self, path: Path):
        with path.open("rb") as stream:
            data = stream.read(4_000_001)
        if len(data) > 4_000_000:
            raise ValueError("Import exceeds 4 MB.")
        items = json.loads(data)
        if (not isinstance(items, dict) or set(items) != {"version", "records"} or
                type(items["version"]) is not int or items["version"] != 1 or
                not isinstance(items["records"], list) or len(items["records"]) > LIMIT):
            raise ValueError("Invalid memory export.")
        if any(not isinstance(row, dict) or set(row) != {"category","title","body","tags"} for row in items["records"]):
            raise ValueError("Invalid record fields.")
        if items["records"]:
            self.save([Record(**row) for row in items["records"]])
        else:
            with self.database() as db:
                self.require(db)

    def export_data(self, path: Path):
        if path.suffix.lower() != ".json":
            raise ValueError("Choose a JSON export filename.")
        with self.database() as db:
            self.require(db)
            data = self._archive(db)
        with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
        try:
            temporary.write_bytes(data)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def extract(question: str):
    """Propose a sentence for review. Never writes a record."""
    for prefix, category in (("i prefer ", "Preference"), ("my project ", "Project"),
                             ("i want to learn ", "Learning objective"), ("i am ", "Fact")):
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", question):
            if sentence.strip().casefold().startswith(prefix):
                return Record(category, sentence.strip()[:80], sentence.strip())
    return Record("Note", "", question[:4000])
