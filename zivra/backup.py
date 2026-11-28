"""Portable logical backups. Restore publishes a fresh profile after validating every store."""
import argparse
import sqlite3
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import os
from tempfile import TemporaryDirectory, mkdtemp

from zivra.config import Settings, data_directory
from zivra.memory.knowledge import Knowledge
from zivra.memory.personal import PersonalMemory, Record, SECRET
from zivra.productivity.routines import Routines
from zivra.productivity.tasks import Tasks
from zivra.tools.paths import read_regular

LIMIT = 48 * 1024 * 1024
PREFERENCES = ("minimize_to_tray", "onboarding_dismissed")
SCHEMAS = {"settings": 1, "memory": 1, "tasks": 2, "workflows": 2, "knowledge": 2}


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def fields(value, keys):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise ValueError("Unexpected backup fields.")


def rows(value, limit):
    if not isinstance(value, list) or len(value) > limit:
        raise ValueError("Invalid backup record count.")
    return value


def safe_text(value, limit):
    if not isinstance(value, str) or len(value) > limit or "\0" in value or SECRET.search(value):
        raise ValueError("Invalid field or possible credential in backup.")
    return value


def export_profile(directory, output, *, memory=False, knowledge=False):
    settings = Settings(directory)
    task_rows = Tasks(directory).rows()
    records = []
    if memory:
        store = PersonalMemory(directory)
        with store.database() as db:
            store.require(db)
            records = json.loads(store._archive(db))["records"]
    docs = []
    if knowledge:
        with Knowledge(directory).database() as db:
            for key, name, digest in db.execute("SELECT id,name,digest FROM document ORDER BY id"):
                chunks = [r[0] for r in db.execute("SELECT text FROM passage WHERE doc=? ORDER BY number", (key,))]
                text = "".join(s[:420] for s in chunks[:-1]) + (chunks[-1] if chunks else "")
                docs.append({"name": name, "digest": digest, "text": text})
    data = {"settings": {key: settings.get(key) for key in PREFERENCES},
            "tasks": [list(row) for row in task_rows], "memory": records,
            "workflows": [list(row) for row in Routines(directory).all()], "knowledge": docs}
    # Validate with the same domain constraints as restore before creating a user-visible file.
    with TemporaryDirectory() as temp:
        populate(Path(temp), data)
    manifest = {"format": "zivra-profile", "version": 1, "schemas": SCHEMAS,
                "created": datetime.now(timezone.utc).isoformat(), "sha256": sha256(canonical(data)).hexdigest()}
    raw = canonical({"manifest": manifest, "data": data})
    if len(raw) > LIMIT:
        raise ValueError("Backup exceeds the 48 MiB limit.")
    # Exclusive creation protects existing files, including live databases.
    with output.open("xb") as stream:
        try:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        except OSError:
            stream.close()
            output.unlink(missing_ok=True)
            raise
    return summary(data)


def summary(data):
    return {key: len(items) for key, items in data.items()}


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field.")
        result[key] = value
    return result


def load(path):
    raw = read_regular(path, LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError("Backup exceeds the 48 MiB limit.")
    obj = json.loads(raw, object_pairs_hook=unique_fields)
    fields(obj, ("manifest", "data"))
    meta = obj["manifest"]
    fields(meta, ("format", "version", "schemas", "created", "sha256"))
    if (meta["format"] != "zivra-profile" or type(meta["version"]) is not int or meta["version"] != 1
            or canonical(meta["schemas"]) != canonical(SCHEMAS)):
        raise ValueError("Unsupported backup format or schema versions.")
    data = obj["data"]
    if sha256(canonical(data)).hexdigest() != meta["sha256"]:
        raise ValueError("Backup checksum mismatch.")
    return data, meta["sha256"]


def populate(directory, data):
    fields(data, SCHEMAS)
    fields(data["settings"], PREFERENCES)
    settings = Settings(directory)
    for key, value in data["settings"].items():
        settings.set(key, value)
    memory = PersonalMemory(directory)
    records = []
    for entry in rows(data["memory"], 200):
        fields(entry, ("category", "title", "tags", "body"))
        records.append(Record(**entry))
    if records:
        memory.enable(True)
        memory.save(records)
        memory.enable(False)

    tasks = Tasks(directory)
    mapping = {}
    items = rows(data["tasks"], 1000)
    for row in items:
        if not isinstance(row, list) or len(row) != 7:
            raise ValueError("Invalid task record.")
    for key, parent, title, category, priority, due, done in sorted(items, key=lambda r: r[1] is not None):
        if (type(key) is not int or key < 1 or key in mapping or type(done) is not int or done not in (0,1)
                or parent is not None and (type(parent) is not int or parent not in mapping)):
            raise ValueError("Invalid or duplicate task identifier, parent or status.")
        for value, limit in ((title,180), (category,80), (priority,10), (due,16)):
            safe_text(value, limit)
        mapping[key] = tasks.add(title, category, priority, due, mapping.get(parent))
        if done:
            tasks.complete(mapping[key], True)

    routines = Routines(directory)
    for row in rows(data["workflows"], 1000):
        if not isinstance(row, list) or len(row) != 2:
            raise ValueError("Invalid workflow record.")
        name, steps = row
        safe_text(name, 80)
        safe_text(json.dumps(steps, ensure_ascii=False), 8000)
        routines.save(name, steps)

    library = Knowledge(directory)
    with library.database() as db:
        for doc in rows(data["knowledge"], 64):
            fields(doc, ("name", "digest", "text"))
            name = safe_text(doc["name"], 255)
            text = safe_text(doc["text"], 512 * 1024)
            digest = safe_text(doc["digest"], 64)
            if (not name.strip() or any(c in name for c in "/\\:") or name in (".","..")
                    or not text.strip() or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest)):
                raise ValueError("Invalid knowledge metadata or empty document.")
            key = db.execute("INSERT INTO document(name,digest) VALUES(?,?)", (name,digest)).lastrowid
            db.executemany("INSERT INTO passage(text,doc,number) VALUES(?,?,?)",
                           ((text[i:i+480], key, n) for n,i in enumerate(range(0,len(text),420),1)))


def preview(path):
    data, digest = load(path)
    with TemporaryDirectory() as temp:
        populate(Path(temp), data)
    return {"sha256": digest, "counts": summary(data)}


def restore(path, parent, expected_digest):
    data, digest = load(path)
    if digest != expected_digest:
        raise ValueError("Backup changed after preview.")
    with TemporaryDirectory(dir=parent) as temp:
        staged = Path(temp) / "profile"
        populate(staged, data)
        container = Path(mkdtemp(prefix="ZIVRA-restored-", dir=parent))
        destination = container / "profile"
        try:
            staged.rename(destination)
        except OSError:
            container.rmdir()
            raise
    return destination


def erase_profile(directory, confirmation):
    """Erase recognized stores only with exact path confirmation and exclusive desktop ownership."""
    from PySide6.QtCore import QLockFile
    from zivra.tools.paths import selected
    directory = selected(directory).resolve()
    if confirmation != str(directory):
        raise ValueError("Pass the exact absolute profile path as confirmation.")
    expected = {"settings": {"settings", "history"}, "memory": {"record", "consent"}, "tasks": {"task"},
                "objectives": {"checkpoint"}, "knowledge": {"document", "passage"}, "routines": {"routine"}}
    lock = QLockFile(str(directory / "instance.lock"))
    if not lock.tryLock(0):
        raise ValueError("Quit ZIVRA before erasing its profile.")
    try:
        paths = []
        for name, tables in expected.items():
            path = directory / (name + ".sqlite3")
            if path.exists():
                selected(path)
                from contextlib import closing
                with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
                    existing = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if not tables <= existing:
                    raise ValueError("Unrecognized database. Inspect the profile before deletion.")
                paths.extend([Path(str(path) + suffix) for suffix in ("-shm","-wal","-journal")])
                paths.append(path)
        for path in paths:
            if path.exists():
                selected(path)
        for path in paths:
            path.unlink(missing_ok=True)
    finally:
        lock.unlock()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="operation", required=True)
    export = subs.add_parser("export")
    export.add_argument("--memory", action="store_true")
    export.add_argument("--knowledge", action="store_true")
    export.add_argument("file", type=Path)
    subs.add_parser("preview").add_argument("file", type=Path)
    create = subs.add_parser("restore")
    create.add_argument("file", type=Path)
    create.add_argument("--parent", type=Path, required=True)
    create.add_argument("--sha256", required=True, help="Digest from the reviewed preview.")
    erase = subs.add_parser("erase", help="Delete recognized application stores while ZIVRA is closed.")
    erase.add_argument("--confirm-profile", required=True)
    args = parser.parse_args()
    try:
        if args.operation == "export":
            print(json.dumps(export_profile(data_directory(), args.file, memory=args.memory, knowledge=args.knowledge)))
        elif args.operation == "preview":
            print(json.dumps(preview(args.file)))
        elif args.operation == "erase":
            erase_profile(data_directory(), args.confirm_profile)
            print("Recognized profile databases removed.")
        else:
            print(restore(args.file, args.parent, args.sha256))
    except (OSError, ValueError, TypeError, RecursionError, RuntimeError, sqlite3.Error) as exc:
        parser.exit(1, f"Backup operation failed: {exc}\n")


if __name__ == "__main__":
    main()
