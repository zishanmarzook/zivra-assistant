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
