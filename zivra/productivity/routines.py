"""Manual and locally scheduled read-only workflows with transactional occurrence claims."""
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
import json
import sqlite3
from time import monotonic
from threading import Event

from zivra.tools.local import Context, REGISTRY, run_tool

TOOLS = {"System report":"system.status", "Open tasks":"tasks.open", "Knowledge inventory":"knowledge.inventory",
         "Search knowledge":"knowledge.search", "Search saved memory":"memory.search", "Local date":"clock.local"}
STEPS = tuple(TOOLS)
INTERVALS = {"Once":0, "Daily":1, "Weekly":7}
FORMAT = "%Y-%m-%d %H:%M"


@dataclass(frozen=True)
class Action:
    label: str
    query: str = ""
    when: str = "Always"

    @classmethod
    def parse(cls, item):
        if isinstance(item, str):
            item = {"label":item}
        if not isinstance(item, dict) or set(item) - {"label","query","when"}:
            raise ValueError("Unsupported workflow action fields.")
        action = cls(**item) if "label" in item else None
        if not action or type(action.label) is not str or action.label not in TOOLS:
            raise ValueError("Unknown workflow action.")
        if type(action.query) is not str or len(action.query) > 180 or action.when not in ("Always","If open tasks"):
            raise ValueError("Invalid workflow filter or condition.")
        if action.query and not REGISTRY[TOOLS[action.label]].takes_query:
            raise ValueError("This step does not accept a search term.")
        if action.label.startswith("Search") and not action.query.strip():
            raise ValueError("Enter a search term.")
        return action

    def describe(self):
        return self.label + (f" ({self.query})" if self.query else "") + (
            " · if open tasks" if self.when == "If open tasks" else "")


def validate(steps):
    if not isinstance(steps, list) or not 1 <= len(steps) <= 6:
        raise ValueError("Choose one to six supported report steps.")
    return [Action.parse(s) for s in steps]


@dataclass(frozen=True)
class Occurrence:
    schedule: int
    run: int
    name: str
    steps: tuple


class Routines:
    def __init__(self, directory):
        self.directory = directory
        self.path = directory / "routines.sqlite3"

    @contextmanager
    def database(self):
        with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            version, = db.execute("PRAGMA user_version").fetchone()
            if version not in (0, 1, 2):
                raise ValueError("Unsupported workflow database.")
            if version == 0:
                db.execute("CREATE TABLE routine(name TEXT PRIMARY KEY, steps TEXT NOT NULL)")
            if version < 2:
                db.execute("""CREATE TABLE schedule(id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT REFERENCES routine(name) ON DELETE CASCADE, frequency TEXT NOT NULL,
                    first_due TEXT NOT NULL, due TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, consumed INTEGER NOT NULL DEFAULT 0,
                    UNIQUE(name,frequency,first_due))""")
                db.execute("CREATE INDEX due_schedule ON schedule(enabled,due)")
                db.execute("""CREATE TABLE run(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
                    trigger TEXT NOT NULL, started TEXT NOT NULL, status TEXT NOT NULL)""")
                db.execute("PRAGMA user_version=2")
            yield db

    def save(self, name, steps, *, replace=False):
        validate(steps)
        name = name.strip()
        if not name or len(name) > 80:
            raise ValueError("Use a workflow name of 1–80 characters.")
        with self.database() as db:
            if replace:
                if not db.execute("UPDATE routine SET steps=? WHERE name=?", (json.dumps(steps),name)).rowcount:
                    raise ValueError("Workflow no longer exists.")
                db.execute("UPDATE schedule SET enabled=0 WHERE name=?", (name,))
            else:
                try:
                    db.execute("INSERT INTO routine VALUES(?,?)", (name, json.dumps(steps)))
                except sqlite3.IntegrityError as error:
                    raise ValueError("Choose an unused workflow name.") from error

    def all(self):
        with self.database() as db:
            return [(name,json.loads(steps)) for name,steps in db.execute("SELECT * FROM routine ORDER BY name")]

    def remove(self, name):
        with self.database() as db:
            db.execute("DELETE FROM routine WHERE name=?", (name,))

    def schedule(self, name, frequency, due, *, reviewed=None):
        if frequency not in INTERVALS or datetime.strptime(due, FORMAT).strftime(FORMAT) != due:
            raise ValueError("Select a valid recurrence and local date/time.")
        with self.database() as db:
            row = db.execute("SELECT steps FROM routine WHERE name=?", (name,)).fetchone()
            if not row:
                raise ValueError("Select a saved workflow.")
            steps = json.loads(row[0])
            validate(steps)
            if reviewed is not None and steps != reviewed:
                raise ValueError("Workflow changed. Review the current steps before scheduling.")
            try:
                db.execute("INSERT INTO schedule(name,frequency,first_due,due) VALUES(?,?,?,?)",
                           (name,frequency,due,due))
            except sqlite3.IntegrityError as error:
                raise ValueError("That schedule already exists.") from error

    def schedules(self):
        with self.database() as db:
            return db.execute("SELECT id,name,frequency,due,enabled FROM schedule ORDER BY due,id").fetchall()

    def set_enabled(self, identifier, enabled, *, reviewed=None):
        with self.database() as db:
            if enabled and reviewed is not None:
                row = db.execute("SELECT r.steps FROM routine r JOIN schedule s ON r.name=s.name WHERE s.id=?",
                                 (identifier,)).fetchone()
                if not row or json.loads(row[0]) != reviewed:
                    raise ValueError("Workflow changed. Review the current steps before enabling.")
            if not db.execute("UPDATE schedule SET enabled=? WHERE id=? AND consumed=0",
                              (bool(enabled),identifier)).rowcount:
                raise ValueError("This schedule has already finished or was removed.")

    def unschedule(self, identifier):
        with self.database() as db:
            db.execute("DELETE FROM schedule WHERE id=?", (identifier,))

    @staticmethod
    def _start(db, name, trigger, now):
        identifier = db.execute("INSERT INTO run(name,trigger,started,status) VALUES(?,?,?,'Started')",
                                (name,trigger,now.isoformat(timespec="seconds"))).lastrowid
        db.execute("DELETE FROM run WHERE id <= ?", (identifier-100,))
        return identifier

    def claim_due(self, now):
        if not self.path.exists():
            return None
        with self.database() as db:
            row = db.execute("""SELECT s.id,s.name,s.frequency,s.due,r.steps FROM schedule s JOIN routine r
                    ON r.name=s.name WHERE enabled=1 AND due <= ? ORDER BY due,s.id LIMIT 1""",
                             (now.strftime(FORMAT),)).fetchone()
            if row is None:
                return None
            identifier, name, frequency, due, raw = row
            steps = json.loads(raw)
            validate(steps)
            days = INTERVALS[frequency]
            if days:
                initial = datetime.strptime(due, FORMAT)
                jumps = (now-initial) // timedelta(days=days) + 1
                following = initial + timedelta(days=days*jumps)
                db.execute("UPDATE schedule SET due=? WHERE id=?", (following.strftime(FORMAT),identifier))
            else:
                db.execute("UPDATE schedule SET enabled=0,consumed=1 WHERE id=?", (identifier,))
            run = self._start(db, name, frequency, now)
            return Occurrence(identifier, run, name, tuple(steps))

    def recover_interrupted(self):
        """Called once after acquiring exclusive desktop ownership, before starting workers."""
        if not self.path.exists():
            return 0
        with self.database() as db:
            return db.execute("UPDATE run SET status='Interrupted' WHERE status IN ('Started','Running')").rowcount

    def history(self):
        with self.database() as db:
            return db.execute("SELECT name,trigger,started,status FROM run ORDER BY id DESC LIMIT 50").fetchall()

    def run(self, steps, dispatch, cancel, *, name="Manual report", occurrence=None,
            raise_on_failure=False, deadline=None):
        actions = validate(steps)
        with self.database() as db:
            if occurrence:
                identifier = occurrence.run
                if tuple(steps) != occurrence.steps or not db.execute(
                    "UPDATE run SET status='Running' WHERE id=? AND name=? AND status='Started'",
                    (identifier, occurrence.name),
                ).rowcount:
                    raise ValueError("Occurrence changed or already consumed.")
            else:
                identifier = self._start(db, name, "Manual", datetime.now())
        deadline = min(monotonic() + 30, deadline) if deadline is not None else monotonic() + 30
        results = []
        status = "Completed"
        ctx = Context(self.directory,dispatch)
        for action in actions:
            step = action.describe()
            if cancel.is_set() or monotonic() >= deadline:
                results.append("Stopped before " + step)
                status = "Stopped"
                break
            try:
                if action.when == "If open tasks":
                    from .tasks import Tasks
                    if not any(not row[-1] for row in Tasks(self.directory).rows()):
                        results.append(f"Skipped {step}: condition unmet.")
                        continue
                tool = REGISTRY[TOOLS[action.label]]
                value = run_tool(tool.name, {"query":action.query} if tool.takes_query else {},
                                 ctx, {tool.capability}, Event())
                results.append(f"{step}\n{value}")
            except Exception as error:
                results.append(f"Stopped at {step}: {error}")
                status = "Failed"
                break
        with self.database() as db:
            db.execute("UPDATE run SET status=? WHERE id=?", (status,identifier))
        report = "\n\n".join(results)
        if raise_on_failure and status != "Completed":
            raise RuntimeError(report)
        return report
