"""Filesystem checks for explicitly selected local paths on Windows and POSIX."""
import os
from pathlib import Path
import stat


def linked(path):
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def selected(path):
    if not isinstance(path, Path) or ".." in path.parts or path.drive.startswith("\\\\"):
        raise ValueError("Choose a local path without traversal or network components.")
    path = path.absolute()
    if any(linked(part) for part in (path, *path.parents)):
        raise ValueError("Choose a path without symbolic links or junctions.")
    return path


def read_regular(path, limit):
    path = selected(path)
    before = path.stat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        raise ValueError("Choose a regular file without links.")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        info = os.fstat(stream.fileno())
        if info.st_nlink != 1 or not os.path.samestat(info, before) or not os.path.samestat(info, selected(path).stat()):
            raise ValueError("The selected file changed during inspection.")
        return stream.read(limit)
