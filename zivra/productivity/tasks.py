"""Local tasks with explicit, in-process due reminders."""
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
import sqlite3

from zivra.memory.personal import SECRET


class Tasks:
    def __init__(self, directory: Path):
        self.path = directory / "tasks.sqlite3"

    @contextmanager
    def database(self):
        with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            version, = db.execute("PRAGMA user_version").fetchone()
            if version == 0:
                db.execute("""CREATE TABLE task(id INTEGER PRIMARY KEY, parent INTEGER REFERENCES task(id)
                    ON DELETE CASCADE, title TEXT NOT NULL, category TEXT, priority TEXT, due TEXT,
                    done INTEGER DEFAULT 0, remind INTEGER DEFAULT 0, notified INTEGER DEFAULT 0)""")
                db.execute("CREATE INDEX due_tasks ON task(remind,done,notified,due)")
                db.execute("PRAGMA user_version=1")
            elif version != 1:
                raise ValueError("Unsupported tasks database version.")
            yield db

    def add(self, title, category="", priority="Normal", due="", parent=None, remind=False):
        if not title.strip() or len(title) > 180 or len(category) > 80 or SECRET.search(title+" "+category):
            raise ValueError("Enter a short title and category without credentials.")
        if priority not in ("Low", "Normal", "High") or (remind and not due):
            raise ValueError("Invalid priority or missing reminder date.")
        if due and datetime.strptime(due, "%Y-%m-%d %H:%M").strftime("%Y-%m-%d %H:%M") != due:
            raise ValueError("Use YYYY-MM-DD HH:MM in local time.")
        with self.database() as db:
            if db.execute("SELECT count(*) FROM task").fetchone()[0] >= 1000:
                raise ValueError("Task limit reached.")
            if parent is not None and not db.execute("SELECT 1 FROM task WHERE id=? AND parent IS NULL",
                                                      (parent,)).fetchone():
                raise ValueError("Select a top-level task for the parent.")
            return db.execute("INSERT INTO task(parent,title,category,priority,due,remind) VALUES(?,?,?,?,?,?)",
                              (parent,title.strip(),category.strip(),priority,due,bool(remind))).lastrowid

    def rows(self, query=""):
        with self.database() as db:
            return db.execute("""SELECT id,parent,title,category,priority,due,done FROM task
                       WHERE instr(lower(title || ' ' || category),lower(?))>0
                       ORDER BY coalesce(parent,id),id""", (query,)).fetchall()

    def complete(self, identifier, done):
        with self.database() as db:
            db.execute("UPDATE task SET done=? WHERE id=?", (bool(done), identifier))

    def remove(self, identifier):
        with self.database() as db:
            db.execute("DELETE FROM task WHERE id=?", (identifier,))

    def due(self, now):
        if not self.path.exists():
            return []
        with self.database() as db:
            rows = db.execute("""SELECT id,title FROM task WHERE done=0 AND remind=1 AND notified=0
                      AND due<=? ORDER BY due LIMIT 5""", (now.strftime("%Y-%m-%d %H:%M"),)).fetchall()
            db.executemany("UPDATE task SET notified=1 WHERE id=?", ((i,) for i, _ in rows))
            return [title for _, title in rows]
