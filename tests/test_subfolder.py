"""A project (``pbrain.toml``) in a subfolder of the git repository: paths are relative to it."""

from datetime import date, timedelta

import pytest

from conftest import PAGE
from pbrain import wiki
from pbrain.config import load
from pbrain.gitutil import changed_files
from pbrain.reuse.duplicates import find_duplicates


@pytest.fixture
def nested(tmp_path, helpers):
    """Git repo at ``tmp_path``, pbrain project in ``app/``, everything committed yesterday."""
    helpers.init_repo(tmp_path)
    root = tmp_path / "app"
    helpers.write(root, "pbrain.toml", 'project = "demo"\n[check]\nruff = false\n')
    helpers.write(root, "src/app.py", "def total(x):\n    return x + 1\n")
    helpers.write(root, "docs/wiki/totals.md", PAGE.format(verified=date.today().isoformat()))
    helpers.write(root, "docs/wiki/index.md", "- [Totals](totals.md) - totals\n")
    helpers.write(tmp_path, "outside.py", "x = 1\n")
    yesterday = date.today() - timedelta(days=1)
    helpers.commit_all(tmp_path, f"{yesterday.isoformat()}T12:00:00")
    return root


def test_changed_files_are_relative_to_the_project(nested, helpers):
    helpers.write(nested, "src/app.py", "def total(x):\n    return 0\n")
    helpers.write(nested, "src/new.py", "y = 1\n")
    helpers.write(nested.parent, "outside.py", "x = 2\n")
    assert changed_files(nested) == ["src/app.py", "src/new.py"]
    helpers.git(nested.parent, "add", "-A")
    assert changed_files(nested, staged=True) == ["src/app.py", "src/new.py"]


def test_drift_is_reported_in_a_subfolder_project(nested, helpers, run_cli):
    helpers.write(nested, "src/app.py", "def total(x):\n    return x + 2\n")
    code, out, _ = run_cli("--root", nested, "check")
    assert code == 0, out
    assert "WARNING  wiki: totals.md: DRIFT: `src/app.py::total`: function body changed" in out


def test_unchanged_function_is_not_drift_in_a_subfolder_project(nested, helpers):
    helpers.write(nested, "src/app.py", "def total(x):\n    return x + 1\n\n\ny = 2\n")
    git = wiki.Git(nested)
    assert wiki.drift(git, "src/app.py::total", date.today().isoformat()) is None


def test_hook_environment_of_a_linked_worktree(nested, helpers, monkeypatch, tmp_path_factory):
    """Hooks of a linked worktree export GIT_DIR, which makes git take the cwd as the top."""
    linked = tmp_path_factory.mktemp("linked") / "tree"
    helpers.git(nested.parent, "worktree", "add", "-q", str(linked))
    root = linked / "app"
    helpers.write(root, "src/app.py", "def total(x):\n    return x + 2\n")
    helpers.git(linked, "add", "-A")
    git_dir = (linked / ".git").read_text(encoding="utf-8").partition(":")[2].strip()
    monkeypatch.setenv("GIT_DIR", git_dir)
    assert changed_files(root, staged=True) == ["src/app.py"]
    assert wiki.drift(wiki.Git(root), "src/app.py::total", date.today().isoformat())


def test_duplicates_only_reports_functions_new_since_head(nested, helpers):
    body = (
        "(rows):\n    result = 0\n    for row in rows:\n"
        "        result += row['price'] * row['count']\n    return result\n"
    )
    helpers.write(nested, "pbrain.toml", 'project = "demo"\n[reuse]\nroots = ["src"]\n')
    helpers.write(nested, "src/a.py", "def order_sum" + body)
    helpers.write(nested, "src/b.py", "def basket_sum" + body)
    helpers.commit_all(nested.parent)
    assert find_duplicates(load(nested), ["src/b.py"]) == []
    helpers.write(nested, "src/b.py", "def basket_sum" + body + "\n\ndef cart_sum" + body)
    findings = find_duplicates(load(nested), ["src/b.py"])
    assert findings
    assert {finding["new"].split()[-1] for finding in findings} == {"cart_sum"}
