import json
from hashlib import sha256
import pytest

from zivra.backup import export_profile, preview, restore, canonical
from zivra.config import Settings
from zivra.memory.knowledge import Knowledge
from zivra.memory.personal import PersonalMemory, Record
from zivra.productivity.routines import Routines
from zivra.productivity.tasks import Tasks


def test_restore_separate_profile_without_authority(tmp_path):
    root = tmp_path / "original"
    settings = Settings(root)
    settings.set("remember_history", True)
    settings.record("private command", "private result")
    p = PersonalMemory(root)
    p.enable(True)
    p.save([Record("Note","Graph","Review topological order")])
    tasks = Tasks(root)
    parent = tasks.add("Study")
    tasks.add("Chapter", parent=parent)
    Routines(root).save("report", ["Local date"])
    file = tmp_path / "doc.txt"
    file.write_text("Robotics " * 180)
    Knowledge(root).import_file(file)
    archive = tmp_path / "backup.json"
    export_profile(root, archive, memory=True, knowledge=True)
    assert "private command" not in archive.read_text()
    report = preview(archive)
    copy = restore(archive, tmp_path, report["sha256"])
    assert copy != root and len(Tasks(copy).rows()) == 2
    assert Routines(copy).all() == Routines(root).all() and not Routines(copy).schedules()
    assert Knowledge(copy).search(1,"Robotics") == Knowledge(root).search(1,"Robotics")
    assert not PersonalMemory(copy).state() and not Settings(copy).get("remember_history")
    with pytest.raises(FileExistsError):
        export_profile(root, archive)


@pytest.mark.parametrize("change", ["corrupt","version","duplicate","changed","credential"])
def test_reject_backup_without_partial_restore(tmp_path, change):
    root = tmp_path / "original"
    archive = tmp_path / "out.json"
    Tasks(Settings(root).directory).add("Task")
    export_profile(root, archive)
    data = json.loads(archive.read_bytes())
    checksum = data["manifest"]["sha256"]
    if change == "version":
        data["manifest"]["version"] = 2
    elif change == "corrupt":
        data["data"]["tasks"].clear()
    else:
        rows = data["data"]["tasks"]
        if change == "credential":
            rows[0][2] = "password = synthetic"
        elif change == "duplicate":
            rows.append(rows[0])
        else:
            rows[0][2] = "New title"
        data["manifest"]["sha256"] = sha256(canonical(data["data"])).hexdigest()
        if change != "changed":
            checksum = data["manifest"]["sha256"]
    archive.write_bytes(canonical(data))
    with pytest.raises(ValueError):
        restore(archive, tmp_path, checksum)
    assert not list(tmp_path.glob("ZIVRA-restored-*")) and Tasks(root).rows()[0][2] == "Task"


def test_erase_requires_ownership_and_preserves_unrelated_files(tmp_path):
    from PySide6.QtCore import QLockFile
    from zivra.backup import erase_profile
    Settings(tmp_path)
    other = tmp_path / "private.txt"
    other.touch()
    lock = QLockFile(str(tmp_path/"instance.lock"))
    assert lock.tryLock(0)
    try:
        with pytest.raises(ValueError, match="Quit"):
            erase_profile(tmp_path, str(tmp_path))
    finally:
        lock.unlock()
    with pytest.raises(ValueError, match="confirmation"):
        erase_profile(tmp_path, "yes")
    erase_profile(tmp_path, str(tmp_path))
    assert other.exists() and not (tmp_path/"settings.sqlite3").exists()
