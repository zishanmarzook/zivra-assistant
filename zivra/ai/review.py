"""Mechanical checks against collected evidence; entailment requires human review."""
import re


def review(answer, evidence):
    notes = []
    for line in re.split(r"\n+|(?<=[.!?])\s+(?!\[E)", answer)[:60]:
        if not line.strip():
            continue
        refs = {int(n) for n in re.findall(r"\[E([0-9]{1,6})\]", line)}
        unknown = sorted(i for i in refs if not 1 <= i <= len(evidence))
        label = line.strip()[:100]
        if unknown:
            notes.append("Unknown evidence references: " + ", ".join(f"E{i}" for i in unknown))
        if not refs:
            notes.append("Missing citation · " + label)
            continue
        valid = sorted(i for i in refs if 1 <= i <= len(evidence))
        if not valid:
            continue
        passages = [evidence[i-1].content for i in valid]
        ids = ", ".join(f"E{i}" for i in valid)
        quotes = re.findall(r'["“]([^"”\n]{3,300})["”]', line)
        if quotes:
            for quote in quotes:
                matches = [f"E{i}" for i, passage in zip(valid, passages) if quote in passage]
                notes.append(("Direct quote in " + ", ".join(matches) if matches else "Quote missing from " + ids)
                             + " · " + quote)
        else:
            words = set(re.findall(r"\b[a-z]{4,}\b", line.lower())) - {"that", "this", "with", "from", "have"}
            source_words = set(re.findall(r"\b[a-z]{4,}\b", " ".join(passages).lower()))
            verdict = "Potentially unsupported" if words and not words & source_words else "Inspect claim"
            notes.append(f"{verdict} against {ids} · {label}")
    if notes and all(note.startswith("Unknown evidence references") for note in notes):
        return "\n".join(notes)
    if not re.search(r"\[E[0-9]{1,6}\]", answer):
        notes.insert(0, "No evidence IDs cited.")
    return "\n".join(notes[:60] + ["Compare each claim with the labeled evidence above."])
