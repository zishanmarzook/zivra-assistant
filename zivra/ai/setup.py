"""Offline setup guidance using registry layer sizes and local resource observations."""
from pathlib import Path
import platform
import shutil

import psutil

# Official registry manifest layer totals, checked 2026-11-28. Tags can change.
OPTIONS = (
    ("General chat / small laptop / tools", "qwen2.5:0.5b", 397820829),
    ("Programming", "qwen2.5-coder:1.5b", 986061602),
    ("Embeddings", "all-minilm:latest", 45960589),
    ("Screen understanding", "qwen2.5vl:3b", 3200626601),
)


def report(data_dir):
    available = psutil.virtual_memory().available
    # Container RAM can be substantially smaller than the host reading.
    try:
        limit = int(Path("/sys/fs/cgroup/memory.max").read_text())
        used = int(Path("/sys/fs/cgroup/memory.current").read_text())
        available = min(available, max(0, limit - used))
    except (OSError, ValueError):
        pass
    storage = shutil.disk_usage(data_dir).free
    lines = [platform.platform(), f"Available RAM {available/2**30:.1f} GiB",
             f"Free on application data drive {storage/2**30:.1f} GiB",
             "Ollama CLI on PATH" if shutil.which("ollama") else "Ollama CLI not found on PATH",
             "", "Candidate downloads · registry sizes in decimal GB"]
    for purpose, name, size in OPTIONS:
        if storage <= size:
            fit = "insufficient space on this drive"
        elif available <= size:
            fit = "weights exceed available RAM"
        else:
            fit = "weights fit the reported budgets"
        lines.append(f"{purpose}: {name} · {size/1e9:.3f} GB · {fit}")
    lines.extend(["", "Allow additional memory for context and the runtime. Your model drive may differ.",
                  "Start Ollama, then discover installed models. Select one to inspect its advertised capabilities.",
                  "For offline use, choose a local tag. Install models separately only after reviewing their size."])
    return "\n".join(lines)
