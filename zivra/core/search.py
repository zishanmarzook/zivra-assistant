"""Bounded federated search over the current local stores. No second persistent index."""
from dataclasses import dataclass
from pathlib import Path

from zivra.memory.knowledge import Knowledge
from zivra.memory.personal import PersonalMemory
from zivra.productivity.routines import Routines, validate
from zivra.productivity.tasks import Tasks

CATEGORIES = ("Knowledge", "Tasks", "Workflows", "Memory")


@dataclass(frozen=True)
class Match:
    kind: str
    identifier: int | str
    title: str
    excerpt: str


def search(directory: Path, query: str, category: str, include_memory: bool):
    query = query.strip()
    if not query or len(query) > 180 or category not in ("All", *CATEGORIES):
        raise ValueError("Enter a search of up to 180 characters.")
    result = []
    if category in ("All", "Knowledge"):
        library = Knowledge(directory)
        result.extend(Match("Knowledge", h.identifier, f"{h.document} · passage {h.number}", h.text[:200])
                      for h in library.ranked(None, query, 8))
    if category in ("All", "Tasks"):
        result.extend(Match("Tasks", r[0], r[2], f"{r[3]} · {r[4]} · {'Completed' if r[-1] else 'Open'}")
                      for r in Tasks(directory).rows(query)[:12])
    if category in ("All", "Workflows"):
        for name, steps in Routines(directory).all():
            steps = [a.describe() for a in validate(steps)]
            if query.casefold() in " ".join([name,*steps]).casefold():
                result.append(Match("Workflows", name, name, " → ".join(steps)))
                if sum(m.kind == "Workflows" for m in result) >= 12:
                    break
    if include_memory and category in ("All", "Memory"):
        memory = PersonalMemory(directory)
        if memory.state():
            result.extend(Match("Memory", i, r.title, f"{r.category} · {r.body[:160]}")
                          for i, r in memory.records(query)[:12])
    return result
