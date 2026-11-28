"""Bounded, read-only source inspection. Repository code and git hooks are never loaded."""
import ast
import difflib
import fnmatch
import json
import os
from pathlib import Path
import re
import stat
import tomllib

from zivra.memory.personal import SECRET
from zivra.tools.paths import linked as _linked, read_regular, selected

SKIP = {"node_modules", "dist", "build", "vendor", "venv", "env", "coverage", "__pycache__",
        "credentials", "secrets", "private", "target", "site-packages"}
SOURCE = {".py": "Python", ".js": "JavaScript", ".mjs": "JavaScript", ".jsx": "JavaScript"}
MANIFESTS = {"pyproject.toml", "package.json", "requirements.txt", "readme.md", "readme.txt"}


def _rules(directory, file=None):
    """Negations never reopen exclusions. Unsupported patterns stop collection."""
    path = file or directory / ".gitignore"
    if not path.exists() and not path.is_symlink():
        return []
    if _linked(path) or not path.is_file() or path.stat().st_size > 16384:
        raise ValueError("Unsupported .gitignore. Use explicit source-file selection.")
    result = []
    raw = read_regular(path, 16385)
    if len(raw) > 16384:
        raise ValueError("Oversized ignore file.")
    for line in raw.decode("utf-8-sig").splitlines():
        pattern = line.rstrip()
        if not pattern or pattern.startswith(("#", "!")):
            continue
        if any(c in pattern for c in ("\\", "[", "]")):
            raise ValueError("Complex .gitignore pattern. Use explicit source-file selection.")
        anchored = pattern.startswith("/") or "/" in pattern.rstrip("/")
        pattern = pattern.strip("/").casefold()
        # Match zero intermediate directories as well as one or more.
        variants = {pattern}
        while any("**/" in v for v in variants):
            if len(variants) > 32:
                raise ValueError("Complex ignore rule.")
            variants = {alt for v in variants for alt in
                        ((v.replace("**/", "", 1), v.replace("**/", "*/", 1)) if "**/" in v else (v,))}
        result.extend((directory, anchored, p) for p in variants)
    return result


def _text(path, root):
    if _linked(path) or not path.resolve(strict=True).is_relative_to(root):
        raise ValueError("Project path left the selection.")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 32768:
            return ""
        if not os.path.samestat(info, path.stat()) or not path.resolve(strict=True).is_relative_to(root):
            raise ValueError("Project file changed during inspection.")
        raw = stream.read(32769)
        if len(raw) > 32768 or b"\0" in raw:
            return ""
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeError:
            return ""
        return "" if SECRET.search(text) else text


def inspect(ctx, query, check):
    path = ctx.selection
    if not isinstance(path, Path) or not selected(path).is_dir():
        raise ValueError("Select a local project directory.")
    root = selected(path).resolve(strict=True)
    if (root / ".git").is_file() or (root / ".git").is_symlink():
        raise ValueError("Linked Git metadata is outside this inspector's scope. Select source files in Agents.")
    if not (root / ".git").is_dir() and any((parent / ".git" / "HEAD").is_file() or
                                             (parent / ".git").is_file() for parent in root.parents):
        raise ValueError("Select the repository root so its ignore rules apply.")
    excludes = root / ".git" / "info" / "exclude"
    if excludes.is_file() and not excludes.resolve().is_relative_to(root):
        raise ValueError("Repository exclusions point outside the project.")
    pending = [(root, _rules(root, excludes) if excludes.is_file() else [])]
    report, patch = [], ""
    entries = files = 0
    counts = {}
    terms = re.findall(r"\w{3,}", query.casefold())[:16]
    while pending and entries < 600 and files < 48:
        directory, inherited = pending.pop()
        check()
        if _linked(directory) or not directory.resolve(strict=True).is_relative_to(root):
            continue
        rules = inherited + _rules(directory)
        with os.scandir(directory) as children:
            for child in children:
                check()
                entries += 1
                if entries > 600 or files >= 48:
                    break
                item = Path(child.path)
                name = item.name.casefold()
                if (name.startswith(".") or name in SKIP or
                        re.search("secret|credential|password|private.?key|api.?key|token", name) or _linked(item)):
                    continue
                if any(fnmatch.fnmatchcase(item.relative_to(base).as_posix().casefold() if anchored else name, pattern)
                       for base, anchored, pattern in rules):
                    continue
                relative = item.relative_to(root).as_posix()
                if child.is_dir(follow_symlinks=False):
                    if len(item.relative_to(root).parts) < 6 and not (item / ".git").exists():
                        pending.append((item, rules))
                    continue
                language = SOURCE.get(item.suffix.casefold())
                if not language and name not in MANIFESTS:
                    continue
                text = _text(item, root)
                if not text:
                    continue
                files += 1
                kind = language or "Project metadata"
                counts[kind] = counts.get(kind, 0) + 1
                detail = []
                if language == "Python":
                    try:
                        tree = ast.parse(text)
                        detail.extend(f"{n.name}@{n.lineno}" for n in tree.body if isinstance(
                            n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)))
                        bare = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.ExceptHandler) and n.type is None]
                        if bare:
                            detail.append(f"Review bare except at {bare[:5]}")
                        clean = re.sub(r"[ \t]+(?=\r?$)", "", text, flags=re.M)
                        if not patch and text != clean and ast.dump(tree) == ast.dump(ast.parse(clean)):
                            candidate = "".join(difflib.unified_diff(text.splitlines(True), clean.splitlines(True),
                                                f"a/{relative}", f"b/{relative}", n=1))
                            if len(candidate) <= 2400:
                                patch = candidate
                    except (SyntaxError, RecursionError, ValueError):
                        detail.append("Python syntax could not be parsed")
                elif language:
                    detail.extend(re.findall(r"\b(?:function|class)\s+([\w$]+)", text)[:12])
                elif name.startswith("readme"):
                    detail.append(text.strip()[:320])
                else:
                    try:
                        if name == "package.json":
                            deps = list(json.loads(text).get("dependencies", {}).keys())
                        elif name == "pyproject.toml":
                            deps = tomllib.loads(text).get("project", {}).get("dependencies", [])
                        else:
                            deps = text.splitlines()
                        detail.append("Dependencies: " + ", ".join(re.findall(r"^[\w@./-]+", str(d))[0]
                                      for d in deps[:24] if re.match(r"^[\w@./-]+", str(d))))
                    except (ValueError, TypeError, AttributeError, RecursionError):
                        detail.append("Manifest could not be parsed")
                for number, line in enumerate(text.splitlines(), 1):
                    if any(t in line.casefold() for t in terms):
                        detail.append(f"Match L{number}: {line.strip()[:120]}")
                        break
                report.append(f"{relative} ({kind}, {len(text.splitlines())} lines) " + " · ".join(detail)[:500])
    header = f"Inspected {files} files within traversal limits. " + ", ".join(f"{k}: {v}" for k,v in counts.items())
    if pending or entries >= 600 or files >= 48:
        header += " Partial inventory (limit reached)."
    return header + "\n" + "\n".join(report) + ("\n\nProposed whitespace diff (preview only)\n" + patch if patch else "")
