"""Local tasks with explicit, in-process due reminders."""
from contextlib import closing, contextmanager
from datetime import datetime, timedelta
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
            if version in (0, 1):
                db.execute("ALTER TABLE task ADD COLUMN repeat_days INTEGER DEFAULT 0")
                db.execute("PRAGMA user_version=2")
            elif version != 2:
                raise ValueError("Unsupported tasks database version.")
            yield db

    def add(self, title, category="", priority="Normal", due="", parent=None, remind=False, repeat_days=0):
        if not title.strip() or len(title) > 180 or len(category) > 80 or SECRET.search(title+" "+category):
            raise ValueError("Enter a short title and category without credentials.")
        if type(repeat_days) is not int or repeat_days not in (0, 1, 7) or (repeat_days and not remind):
            raise ValueError("A recurring reminder requires notifications and a daily or weekly interval.")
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
            return db.execute("INSERT INTO task(parent,title,category,priority,due,remind,repeat_days) VALUES(?,?,?,?,?,?,?)",
                              (parent,title.strip(),category.strip(),priority,due,bool(remind),repeat_days)).lastrowid

    def open_count(self):
        with self.database() as db:
            return db.execute("SELECT count(*) FROM task WHERE done=0").fetchone()[0]

    def rows(self, query=""):
        with self.database() as db:
            return db.execute("""SELECT id,parent,title,category,priority,due,done FROM task
                       WHERE instr(lower(title || ' ' || category),lower(?))>0
                       ORDER BY coalesce(parent,id),id""", (query,)).fetchall()

    def toggle_reminder(self, identifier):
        with self.database() as db:
            row = db.execute("SELECT due,remind FROM task WHERE id=?", (identifier,)).fetchone()
            if not row or not row[0]:
                raise ValueError("Choose a task with a due date.")
            db.execute("UPDATE task SET remind=? WHERE id=?", (not row[1],identifier))
            return "Reminder disabled." if row[1] else "Reminder enabled for pending occurrences."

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
            rows = db.execute("""SELECT id,title,due,repeat_days FROM task WHERE done=0 AND remind=1 AND notified=0
                      AND due<=? ORDER BY due LIMIT 5""", (now.strftime("%Y-%m-%d %H:%M"),)).fetchall()
            for identifier, _, due, days in rows:
                if days:
                    start = datetime.strptime(due, "%Y-%m-%d %H:%M")
                    interval = timedelta(days=days)
                    following = start + ((now-start)//interval + 1)*interval
                    db.execute("UPDATE task SET due=? WHERE id=?", (following.strftime("%Y-%m-%d %H:%M"),identifier))
                else:
                    db.execute("UPDATE task SET notified=1 WHERE id=?", (identifier,))
            return [row[1] for row in rows]
