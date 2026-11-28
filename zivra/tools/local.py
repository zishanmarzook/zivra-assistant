"""Finite worker-side tools. Paths originate only from the UI's selection context."""
from dataclasses import dataclass
from datetime import datetime
from itertools import islice
from pathlib import Path
from threading import Event
from time import monotonic
from typing import Callable

from zivra.core.commands import Intent
from zivra.tools.paths import linked, selected, read_regular
from zivra.tools.project import inspect as inspect_project
from zivra.memory.extraction import TEXT
from zivra.memory.knowledge import Knowledge
from zivra.memory.personal import PersonalMemory, SECRET


@dataclass(frozen=True)
class Context:
    directory: Path
    dispatch: Callable
    selection: Path | tuple[Path, ...] | None = None


@dataclass(frozen=True)
class LocalTool:
    name: str
    capability: str
    takes_query: bool
    timeout: float
    handle: Callable


def read_source(ctx, query, check):
    paths = ctx.selection if isinstance(ctx.selection, tuple) else (ctx.selection,)
    if not 1 <= len(paths) <= 8:
        raise ValueError("Choose between one and eight source files.")
    sections = []
    for path in paths:
        check()
        if not isinstance(path, Path) or path.suffix.lower() not in TEXT:
            raise ValueError("Select supported regular source or text files.")
        raw = read_regular(path, 8192 // len(paths))
        if SECRET.search(raw.decode("utf-8-sig", errors="replace")):
            raise ValueError("Selected excerpt contains a possible credential.")
        text = raw.decode("utf-8-sig", errors="replace")
        sections.append(f"{path.name} (excerpt, {len(raw)} bytes)\n{text}")
    return "\n\n".join(sections)


def folder(ctx, query, check):
    path = selected(ctx.selection)
    if not path or path.is_symlink() or not path.is_dir():
        raise ValueError("Select a directory.")
    result = []
    sizes = {}
    for item in islice(path.iterdir(), 200):
        check()
        if query.casefold() in item.name.casefold():
            result.append(f"{item.name} · {item.suffix.lower() or 'no extension'}")
            if not linked(item) and item.is_file():
                try:
                    sizes.setdefault(item.stat().st_size, []).append(item.name)
                except OSError:
                    continue
    for size, names in sizes.items():
        if size and len(names) > 1:
            result.append(f"Possible duplicates ({size} bytes each, contents unverified): " + ", ".join(names))
    return "\n".join(result) or "No matching entries among the first 200 directory entries."


def knowledge(ctx, query, check):
    hits = Knowledge(ctx.directory).ranked(None, query, 4)
    return "\n\n".join(f"{h.document} [Passage {h.number}]\n{h.text}" for h in hits) or "No matching passages."


def memory(ctx, query, check):
    rows = PersonalMemory(ctx.directory).records(query)
    return "\n".join(f"{r.title}: {r.body[:400]}" for _, r in rows[:4]) or "No matching approved memories."


def open_tasks(ctx, query, check):
    from zivra.productivity.tasks import Tasks
    rows = Tasks(ctx.directory).rows(query)
    return "\n".join(row[2] for row in rows if not row[-1])[:4000] or "No open tasks."


def inventory(ctx, query, check):
    return "\n".join(name for _, name in Knowledge(ctx.directory).documents()) or "No imported documents."


def system(ctx, query, check):
    return ctx.dispatch(Intent("status"))


REGISTRY = {tool.name: tool for tool in (
    LocalTool("clock.local", "clock.read", False, 1, lambda ctx, query, check: datetime.now().astimezone().isoformat(timespec="minutes")),
    LocalTool("tasks.open", "tasks.read", True, 5, open_tasks),
    LocalTool("knowledge.inventory", "knowledge.read", False, 5, inventory),
    LocalTool("project.inspect", "project.read", True, 12, inspect_project),
    LocalTool("source.read_selected", "source.read", False, 5, read_source),
    LocalTool("files.list_selected", "files.read", True, 5, folder),
    LocalTool("knowledge.search", "knowledge.read", True, 8, knowledge),
    LocalTool("memory.search", "memory.read", True, 8, memory),
    LocalTool("system.status", "system.read", False, 8, system),
)}


def run_tool(name: str, args: dict, context: Context, grants: frozenset, cancel: Event):
    tool = REGISTRY.get(name)
    if tool is None or tool.capability not in grants:
        raise PermissionError("Tool outside granted capabilities.")
    expected = {"query"} if tool.takes_query else set()
    if type(args) is not dict or set(args) != expected:
        raise ValueError("Unexpected tool arguments.")
    query = args.get("query", "")
    if type(query) is not str or len(query) > 512:
        raise ValueError("Invalid tool query.")
    deadline = monotonic() + tool.timeout

    def check():
        if cancel.is_set():
            raise InterruptedError("Task cancelled.")
        if monotonic() >= deadline:
            raise TimeoutError("Tool exceeded its time budget.")

    check()
    result = tool.handle(context, query, check)
    check()
    return result
