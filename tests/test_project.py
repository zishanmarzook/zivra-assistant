from threading import Event
import pytest

from zivra.tools.local import Context, run_tool


def test_project_ignores_and_bounded_diff(tmp_path):
    (tmp_path / ".gitignore").write_text("ignored/**/hidden.py\n*.local.js\n")
    (tmp_path / "ignored").mkdir()
    (tmp_path / "ignored/hidden.py").write_text("never_disclose = True")
    (tmp_path / "credentials.py").write_text("never_disclose = True")
    (tmp_path / "module.py").write_text("def hello():  \n    return 1\n")
    (tmp_path / "app.js").write_text("function start() {}")
    ctx = Context(tmp_path,None,tmp_path)
    result = run_tool("project.inspect", {"query":"hello"}, ctx, {"project.read"}, Event())
    assert "hello@1" in result and "start" in result and "--- a/module.py" in result
    assert "never_disclose" not in result and "hidden.py" not in result
    assert "  \n" in (tmp_path / "module.py").read_text()
    with pytest.raises(ValueError):
        run_tool("project.inspect", {"query":"", "path":"../"}, ctx, {"project.read"}, Event())


def test_project_refuses_complex_ignore(tmp_path):
    (tmp_path / ".gitignore").write_text("[a-z]key.js")
    with pytest.raises(ValueError, match="ignore"):
        run_tool("project.inspect", {"query":"x"}, Context(tmp_path,None,tmp_path), {"project.read"}, Event())


def test_project_skips_symlinks_and_nested_ignore(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    lib = root / "lib"
    lib.mkdir()
    (lib / ".gitignore").write_text("/omit.js")
    (lib / "omit.js").write_text("do_not_read")
    (lib / "include.js").write_text("function allowed(){}")
    outside = tmp_path / "outside.js"
    outside.write_text("external_value")
    try:
        (root / "alias.js").symlink_to(outside)
    except OSError:
        # Windows accounts can lack symlink privileges. Nested ignore remains tested.
        pass
    report = run_tool("project.inspect", {"query":"external_value"}, Context(tmp_path,None,root), {"project.read"}, Event())
    assert "allowed" in report and "alias.js" not in report and "omit.js" not in report


def test_selected_files_reject_traversal_and_credential_excerpt(tmp_path):
    (tmp_path / "sub").mkdir()
    path = tmp_path / "note.py"
    path.write_text("api_key = 'synthetic fixture'")
    for selected in (path, tmp_path / "sub" / ".." / "note.py"):
        with pytest.raises(ValueError):
            run_tool("source.read_selected", {}, Context(tmp_path,None,(selected,)), {"source.read"}, Event())
