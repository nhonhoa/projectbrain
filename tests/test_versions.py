import json
import sys
import time

import pytest

from pbrain import registry, versions
from pbrain.config import load

PIN = "pbrain @ git+https://github.com/owner/projectbrain@v0.1.0\n"


@pytest.fixture
def released(monkeypatch):
    monkeypatch.setattr(versions, "is_editable", lambda: False)
    monkeypatch.setattr(versions, "_direct_url", lambda: {})


def _state():
    return json.loads((registry.home() / "latest.json").read_text(encoding="utf-8"))


def _pbrain_repo(root, helpers, tags):
    helpers.init_repo(root)
    helpers.write(root, "pyproject.toml", '[project]\nname = "pbrain"\n')
    helpers.commit_all(root)
    for tag in tags:
        helpers.git(root, "tag", tag)
    helpers.write(root, "pbrain.toml", 'project = "pb"\n')
    registry.add(root)


def test_parse():
    assert versions.parse("0.12.1") == (0, 12, 1)
    assert versions.parse("0.10.0") > versions.parse("0.9.9")
    assert versions.parse("junk") is None


def test_note_running_records_only_higher_non_editable(released, monkeypatch):
    monkeypatch.setattr(versions, "__version__", "0.5.0")
    versions.note_running()
    assert _state()["version"] == "0.5.0"
    monkeypatch.setattr(versions, "__version__", "0.4.0")
    versions.note_running()
    assert _state()["version"] == "0.5.0"
    monkeypatch.setattr(versions, "__version__", "0.6.0")
    monkeypatch.setattr(versions, "is_editable", lambda: True)
    versions.note_running()
    assert _state()["version"] == "0.5.0"


def test_tag_source_picks_highest_strict_tag(tmp_path, helpers):
    tags = ["v0.2.0", "v0.10.0", "v0.11.0-rc1", "vnext", "v0.9.9"]
    _pbrain_repo(tmp_path, helpers, tags)
    assert versions.latest_known() == "0.10.0"
    assert _state()["source"] == "tag"


def test_tags_of_other_projects_are_ignored(tmp_path, helpers):
    helpers.init_repo(tmp_path)
    helpers.write(tmp_path, "pyproject.toml", '[project]\nname = "other"\n')
    helpers.commit_all(tmp_path)
    helpers.git(tmp_path, "tag", "v9.0.0")
    helpers.write(tmp_path, "pbrain.toml", 'project = "o"\n')
    registry.add(tmp_path)
    assert versions.latest_known() is None


def test_cache_respected_within_the_hour(tmp_path, helpers, monkeypatch):
    _pbrain_repo(tmp_path, helpers, ["v0.2.0"])
    assert versions.latest_known() == "0.2.0"
    helpers.git(tmp_path, "tag", "v0.3.0")
    assert versions.latest_known() == "0.2.0"
    now = time.time()
    monkeypatch.setattr(versions.time, "time", lambda: now + 7200)
    assert versions.latest_known() == "0.3.0"


def _behind(monkeypatch, latest="0.13.0"):
    monkeypatch.setattr(versions, "__version__", "0.12.1")
    monkeypatch.setattr(versions, "latest_known", lambda: latest)


def test_hint_with_git_pin_names_file_and_rewrites_ref(tmp_path, helpers, released, monkeypatch):
    helpers.write(tmp_path, "pbrain.toml", 'project = "d"\n')
    helpers.write(tmp_path, "requirements-dev.txt", "pytest\n" + PIN)
    helpers.init_repo(tmp_path)
    helpers.commit_all(tmp_path)
    _behind(monkeypatch)
    hint = versions.upgrade_hint(load(tmp_path))
    assert "requirements-dev.txt" in hint and "0.12.1" in hint and "0.13.0" in hint
    assert 'pbrain @ git+https://github.com/owner/projectbrain@v0.13.0"' in hint
    assert sys.executable in hint and "\n" not in hint and "v0.1.0" not in hint


def test_hint_without_pin(tmp_path, helpers, released, monkeypatch):
    helpers.write(tmp_path, "pbrain.toml", 'project = "d"\n')
    monkeypatch.setattr(
        versions,
        "_direct_url",
        lambda: {"url": "https://github.com/owner/projectbrain", "vcs_info": {"vcs": "git"}},
    )
    _behind(monkeypatch)
    hint = versions.upgrade_hint(load(tmp_path))
    assert "không có dòng ghim" in hint
    assert "git+https://github.com/owner/projectbrain@v0.13.0" in hint


def test_hint_without_any_url(tmp_path, helpers, released, monkeypatch):
    helpers.write(tmp_path, "pbrain.toml", 'project = "d"\n')
    _behind(monkeypatch)
    assert "nâng pbrain lên 0.13.0" in versions.upgrade_hint(load(tmp_path))


def test_hint_empty_when_current_or_editable(tmp_path, helpers, released, monkeypatch):
    helpers.write(tmp_path, "pbrain.toml", 'project = "d"\n')
    config = load(tmp_path)
    _behind(monkeypatch, "0.12.1")
    assert versions.upgrade_hint(config) == ""
    _behind(monkeypatch)
    monkeypatch.setattr(versions, "is_editable", lambda: True)
    assert versions.upgrade_hint(config) == ""


def test_hint_fails_open(tmp_path, helpers, monkeypatch):
    helpers.write(tmp_path, "pbrain.toml", 'project = "d"\n')

    def boom():
        raise RuntimeError

    monkeypatch.setattr(versions, "latest_known", boom)
    assert versions.upgrade_hint(load(tmp_path)) == ""


def test_session_start_includes_the_line(project, helpers, run_cli, stdin, released, monkeypatch):
    helpers.write(project, "requirements.txt", PIN)
    helpers.commit_all(project)
    _behind(monkeypatch)
    stdin("{}")
    _, out, _ = run_cli("--root", project, "hook", "session-start")
    assert "máy đã có bản 0.13.0" in out and "requirements.txt" in out
