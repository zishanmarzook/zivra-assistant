"""Named manual workflows restricted to bounded local report steps."""
from contextlib import closing
import json
import sqlite3
from time import monotonic

from zivra.core.commands import Intent
from zivra.memory.knowledge import Knowledge
from .tasks import Tasks

STEPS = ("System report", "Open tasks", "Knowledge inventory")


def validate(steps):
    if not isinstance(steps, list) or not 1 <= len(steps) <= 6 or any(s not in STEPS for s in steps):
        raise ValueError("Choose one to six supported report steps.")


class Routines:
    def __init__(self, directory):
        self.directory = directory
        self.path = directory / "routines.sqlite3"

    def query(self, sql, args=()):
        with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
            version, = db.execute("PRAGMA user_version").fetchone()
            if version not in (0, 1):
                raise ValueError("Unsupported workflow database.")
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS routine(name TEXT PRIMARY KEY, steps TEXT NOT NULL)")
            db.execute("PRAGMA user_version=1")
            return db.execute(sql, args).fetchall()

    def save(self, name, steps):
        validate(steps)
        if not name.strip() or len(name) > 80:
            raise ValueError("Use a workflow name of 1–80 characters.")
        try:
            self.query("INSERT INTO routine VALUES(?,?)", (name.strip(), json.dumps(steps)))
        except sqlite3.IntegrityError as error:
            raise ValueError("Choose an unused workflow name.") from error

    def all(self):
        return [(name, json.loads(steps)) for name, steps in self.query("SELECT * FROM routine ORDER BY name")]

    def remove(self, name):
        self.query("DELETE FROM routine WHERE name=?", (name,))

    def run(self, steps, dispatch, cancel):
        validate(steps)
        deadline = monotonic() + 30
        results = []
        for step in steps:
            if cancel.is_set() or monotonic() >= deadline:
                results.append("Stopped before " + step)
                break
            try:
                if step == "System report":
                    value = dispatch(Intent("status"))
                elif step == "Open tasks":
                    rows = Tasks(self.directory).rows()
                    value = "\n".join(row[2] for row in rows if not row[-1])[:4000] or "No open tasks."
                else:
                    rows = Knowledge(self.directory).documents()
                    value = "\n".join(name for _, name in rows) or "No imported documents."
                results.append(f"{step}\n{value}")
            except Exception as error:
                results.append(f"Stopped at {step}: {error}")
                break
        return "\n\n".join(results)
