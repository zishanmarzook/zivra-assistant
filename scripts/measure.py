"""Opt-in CPU/SQLite microbenchmark on a disposable fixture, JSON to stdout."""
import json
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from timeit import repeat
import platform
from zivra.productivity.tasks import Tasks
from zivra.memory.knowledge import Knowledge


def measured(operation):
    return round(median(repeat(operation, number=30, repeat=5)) * 1000/30, 3)


def main():
    with TemporaryDirectory() as temp:
        root = Path(temp)
        tasks = Tasks(root)
        with tasks.database() as db:
            db.executemany("INSERT INTO task(title,category,priority,due) VALUES(?,'study','Normal','')",
                           [(f"Fixture {i}",) for i in range(1000)])
        def original():
            return sum(not t[-1] for t in tasks.rows())
        assert original() == tasks.open_count() == 1000
        library = Knowledge(root)
        source = root/"notes.txt"
        source.write_bytes(b"Study synthetic tree rotations and balanced search.\n"*1800)
        started = perf_counter()
        doc = library.import_file(source)
        indexed_seconds = perf_counter()-started
        report = {"fixture":"zivra-storage-v1", "platform":platform.system(), "tasks":1000,
                  "count_via_full_rows_ms":measured(original), "count_via_sql_ms":measured(tasks.open_count),
                  "document_bytes":source.stat().st_size, "index_seconds":round(indexed_seconds,4),
                  "keyword_lookup_ms":measured(lambda:library.search(doc,"rotations"))}
        print(json.dumps(report,indent=2))


if __name__ == "__main__":
    main()
