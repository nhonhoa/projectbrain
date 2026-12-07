import json
import os
import sys

import pytest

from pbrain import agentskills


def _which(found):
    return lambda command: f"/bin/{command}" if found else None


@pytest.fixture
def home(tmp_path):
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".gemini").mkdir()
    return tmp_path


def test_bundled_source_found_in_checkout():
    for agent in ("claude", "agy", "codex"):
        source = agentskills.bundled_source("herdr", agent)
        assert source is not None and (source / "scripts" / "herdr-comm.ps1").is_file()


def test_skipped_without_herdr(home):
    lines = agentskills.install_skill("herdr", home, _which(False))
    assert lines == ["skill herdr: skipped, `herdr` is not installed on this machine"]
    assert not (home / ".claude" / "skills").exists()


def test_installed_for_present_agents_only(tmp_path):
    (tmp_path / ".codex").mkdir()
    lines = agentskills.install_skill("herdr", tmp_path, _which(True))
    dest = tmp_path / ".agents" / "skills" / "herdr"
    assert (dest / "SKILL.md").is_file()
    assert json.loads((dest / agentskills.MARKER).read_text(encoding="utf-8"))["by"] == "pbrain"
    assert not (tmp_path / ".gemini").exists()
    assert len(lines) == 1 and "installed" in lines[0]


def test_refresh_own_copy_and_leave_foreign(home):
    agentskills.install_skill("herdr", home, _which(True))
    ours = home / ".claude" / "skills" / "herdr" / "SKILL.md"
    ours.write_text("old", encoding="utf-8")
    foreign = home / ".gemini" / "config" / "skills" / "herdr"
    (foreign / agentskills.MARKER).unlink()
    (foreign / "SKILL.md").write_text("hand-made", encoding="utf-8")

    lines = agentskills.install_skill("herdr", home, _which(True))
    assert any("[claude]: updated" in line for line in lines)
    assert any("[agy]: already installed" in line for line in lines)
    assert ours.read_text(encoding="utf-8") != "old"
    assert (foreign / "SKILL.md").read_text(encoding="utf-8") == "hand-made"
    again = agentskills.install_skill("herdr", home, _which(True))
    assert any("up to date" in line for line in again)


@pytest.mark.skipif(sys.platform != "win32", reason="junctions are Windows only")
def test_skillkit_junction_is_left_alone(home, tmp_path_factory):
    import _winapi

    target = tmp_path_factory.mktemp("built")
    (target / "SKILL.md").write_text("linked", encoding="utf-8")
    link = home / ".claude" / "skills" / "herdr"
    link.parent.mkdir(parents=True)
    _winapi.CreateJunction(str(target), str(link))
    lines = agentskills.install_skill("herdr", home, _which(True))
    assert any("[claude]: already installed" in line for line in lines)
    assert agentskills.uninstall_all(home) == [str(home / ".gemini/config/skills/herdr")]
    assert (target / "SKILL.md").read_text(encoding="utf-8") == "linked"
    os.rmdir(link)


def test_uninstall_removes_only_own_copies(home):
    agentskills.install_skill("herdr", home, _which(True))
    foreign = home / ".gemini" / "config" / "skills" / "herdr"
    (foreign / agentskills.MARKER).unlink()
    removed = agentskills.uninstall_all(home)
    assert removed == [str(home / ".claude" / "skills" / "herdr")]
    assert foreign.is_dir()
