"""Explicitly retained evidence snapshots. Grants and executable steps are never serialized."""
from contextlib import closing, contextmanager
from hashlib import sha256
import json
import sqlite3

from zivra.ai.orchestration import Evidence, Operation, Source
from zivra.memory.personal import SECRET


def eligible(task):
    return (not task.request.temporary and Source.MEMORY not in task.request.sources
            and all(s.kind in ("read", "model") for s in task.plan))


def project_key(task, path):
    if Source.PROJECT not in task.request.sources:
        return ""
    if path is None:
        raise ValueError("Choose the project folder again.")
    return sha256(str(path.resolve(strict=True)).encode()).hexdigest()


class Checkpoints:
    def __init__(self, directory):
        self.path = directory / "objectives.sqlite3"

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            version, = db.execute("PRAGMA user_version").fetchone()
            if version == 0:
                db.execute("CREATE TABLE checkpoint(id TEXT PRIMARY KEY, objective TEXT, state TEXT, snapshot TEXT)")
                db.execute("PRAGMA user_version=1")
            elif version != 1:
                raise ValueError("Unsupported checkpoint database.")
            yield db

    def recover_interrupted(self):
        if not self.path.exists():
            return 0
        with self.db() as db:
            return db.execute("UPDATE checkpoint SET state='Interrupted' WHERE state='In progress'").rowcount

    def save(self, task, project, *, active=False):
        if not eligible(task):
            raise PermissionError("Save only non-temporary, read-only objectives without personal memory.")
        data = {"sources": sorted(s.value for s in task.request.sources), "project": project_key(task, project),
                "evidence": [[e.step.name, e.content] for e in task.evidence]}
        raw = json.dumps(data, ensure_ascii=False)
        if len(raw.encode()) > 128_000 or SECRET.search(task.request.objective + raw):
            raise ValueError("Snapshot too large or contains a possible credential.")
        state = task.status
        if state not in ("completed", "failed", "cancelled"):
            state = "In progress" if active else "Previewed"
        with self.db() as db:
            if not db.execute("SELECT 1 FROM checkpoint WHERE id=?", (task.id,)).fetchone():
                if db.execute("SELECT count(*) FROM checkpoint").fetchone()[0] >= 20:
                    raise ValueError("Checkpoint limit reached. Delete an older snapshot.")
            db.execute("INSERT OR REPLACE INTO checkpoint VALUES(?,?,?,?)",
                       (task.id, task.request.objective, state, raw))

    def entries(self):
        with self.db() as db:
            return db.execute("SELECT id,objective,state FROM checkpoint ORDER BY rowid DESC").fetchall()

    def get(self, identifier):
        with self.db() as db:
            row = db.execute("SELECT objective,state,snapshot FROM checkpoint WHERE id=?", (identifier,)).fetchone()
        if not row:
            raise ValueError("Checkpoint was removed.")
        return row[0], row[1], json.loads(row[2])

    def remove(self, identifier):
        with self.db() as db:
            db.execute("DELETE FROM checkpoint WHERE id=?", (identifier,))

    def resume(self, identifier, fresh, project):
        """Only copy the read prefix after the desktop previews a matching fresh request."""
        objective, _, data = self.get(identifier)
        if (not eligible(fresh) or fresh.cursor or fresh.status != "ready" or fresh.request.objective != objective
                or data["sources"] != sorted(s.value for s in fresh.request.sources)
                or data["project"] != project_key(fresh, project)):
            raise PermissionError("Preview a fresh read-only plan with the original objective and source selections.")
        fresh.check()
        restored = []
        for step, (name, content) in zip(fresh.plan, data["evidence"]):
            if step.kind != "read":
                break
            if step.name != name or not isinstance(content, str):
                raise ValueError("Saved evidence differs from the current plan.")
            restored.append(Evidence(step, content))
        fresh.evidence = restored
        fresh.cursor = len(restored)
        fresh.events.extend(Operation(0, e.step.name, "restored saved evidence") for e in restored)
        fresh.result = "\n\n".join(f"[E{i}] {e.step.name} (saved)\n{e.content}" for i,e in enumerate(restored,1))
        fresh.status = "ready" if fresh.next_step else "completed"
