"""Add notices and a reproducible per-file integrity manifest to a Windows folder build."""
from hashlib import file_digest
from importlib.metadata import distribution
from pathlib import Path
from shutil import copyfile, copytree
import sys
import sysconfig


def main():
    root = Path(__file__).resolve().parents[1]
    folder = root / "dist" / "ZIVRA"
    if not (folder/"ZIVRA.exe").is_file():
        raise SystemExit("Build the Windows folder first.")
    notices = folder / "notices"
    copytree(root/"packaging/notices", notices, dirs_exist_ok=True)
    for name in ("psutil","pyinstaller"):
        dist = distribution(name)
        files = [p for p in dist.files if ".dist-info" in str(p) and p.name.lower().startswith(("copying","license"))]
        if not files:
            raise SystemExit(f"Missing license file for {name}.")
        for path in files:
            copyfile(dist.locate_file(path), notices / f"{name}-{path.name}.txt")
    candidates = (Path(sys.base_prefix)/"LICENSE.txt", Path(sysconfig.get_path("stdlib"))/"LICENSE.txt")
    python_license = next((path for path in candidates if path.is_file()), None)
    if not python_license:
        raise SystemExit("Python runtime license missing.")
    copyfile(python_license, notices / "Python-LICENSE.txt")
    manifest = folder / "SHA256SUMS.txt"
    lines = []
    for path in sorted(folder.rglob("*")):
        if path != manifest and path.is_file():
            with path.open("rb") as stream:
                digest = file_digest(stream, "sha256").hexdigest()
            lines.append(f"{digest}  {path.relative_to(folder).as_posix()}")
    manifest.write_text("\n".join(lines)+"\n", encoding="utf-8")
    print(f"Checksummed {len(lines)} distribution files.")


if __name__ == "__main__":
    main()
