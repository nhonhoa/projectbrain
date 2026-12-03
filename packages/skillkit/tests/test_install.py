import pytest

from skillkit import build, install
from skillkit.cli import main


def _setup(repo):
    (skill,) = build.discover(repo)
    build.write(repo, skill)
    return skill, repo.agents["claude"], repo.agents["agy"]


def test_link_and_copy_install(repo):
    skill, claude, agy = _setup(repo)
    assert install.state(skill, claude).kind == "missing"

    install.install(repo, skill, claude)
    install.install(repo, skill, agy)

    dest_c = claude.install_dir / "demo"
    dest_a = agy.install_dir / "demo"
    assert install.is_link(dest_c) and (dest_c / "SKILL.md").is_file()
    assert not install.is_link(dest_a) and (dest_a / install.MARKER).is_file()
    assert install.state(skill, claude).kind == "linked"
    assert install.state(skill, agy).kind == "copy"
    assert "ok" in install.install(repo, skill, agy)


def test_build_refreshes_installed_copies(repo):
    skill, claude, agy = _setup(repo)
    install.install(repo, skill, agy)
    src = skill.source / "SKILL.md"
    src.write_text(src.read_text(encoding="utf-8") + "New line.\n", encoding="utf-8")
    build.write(repo, skill)
    assert install.state(skill, agy).kind == "copy-stale"
    install.refresh_copies(repo, skill)
    assert install.state(skill, agy).kind == "copy"
    assert "New line." in (agy.install_dir / "demo" / "SKILL.md").read_text(encoding="utf-8")


def test_foreign_folder_is_backed_up_not_deleted(repo):
    skill, claude, agy = _setup(repo)
    dest = claude.install_dir / "demo"
    dest.mkdir(parents=True)
    (dest / "SKILL.md").write_text("hand-made", encoding="utf-8")
    assert install.state(skill, claude).kind == "foreign"

    assert install.install(repo, skill, claude, dry_run=True).startswith("would")
    assert not install.is_link(dest)

    install.install(repo, skill, claude)
    assert install.is_link(dest)
    backups = list((repo.backup_dir / "claude").iterdir())
    assert (
        len(backups) == 1 and (backups[0] / "SKILL.md").read_text(encoding="utf-8") == "hand-made"
    )


def test_link_for_a_copy_agent_is_replaced(repo):
    skill, claude, agy = _setup(repo)
    dest = agy.install_dir / "demo"
    dest.parent.mkdir(parents=True)
    install.make_link(skill.output("agy"), dest)
    assert install.state(skill, agy).kind == "link-elsewhere"
    install.install(repo, skill, agy)
    assert not install.is_link(dest) and install.state(skill, agy).kind == "copy"
    assert skill.output("agy").is_dir()  # removing the link kept its target


def test_cli_install_refuses_unbuilt_outputs(repo, capsys):
    root = str(repo.root)
    assert main(["--root", root, "check"]) == 1
    assert main(["--root", root, "install"]) == 1
    assert main(["--root", root, "build"]) == 0
    assert main(["--root", root, "status"]) == 1  # nothing installed yet
    assert main(["--root", root, "install"]) == 0
    assert main(["--root", root, "status"]) == 0
    assert "linked" in capsys.readouterr().out


def _require(repo, command):
    spec = repo.skills_dir / "demo" / "src" / "skill.toml"
    spec.write_text(
        spec.read_text(encoding="utf-8")
        + f'\n[[requires]]\ncommand = "{command}"\ninstall = "https://example.invalid"\n',
        encoding="utf-8",
    )


def test_missing_requirement_skips_install_without_a_terminal(repo, capsys, monkeypatch):
    _require(repo, "no-such-command-skillkit")
    (skill,) = build.discover(repo)
    build.write(repo, skill)
    monkeypatch.setattr("sys.stdin.isatty", lambda: False, raising=False)
    assert main(["--root", str(repo.root), "install"]) == 0
    out = capsys.readouterr().out
    assert "needs `no-such-command-skillkit`" in out and "https://example.invalid" in out
    assert "skipped" in out
    assert install.state(skill, repo.agents["claude"]).kind == "missing"

    assert main(["--root", str(repo.root), "install", "--yes"]) == 0
    assert install.state(skill, repo.agents["claude"]).kind == "linked"


def test_missing_requirement_asks(repo, monkeypatch):
    _require(repo, "no-such-command-skillkit")
    (skill,) = build.discover(repo)
    build.write(repo, skill)
    asked = []
    monkeypatch.setattr("skillkit.cli._ask", lambda q: asked.append(q) or True)
    assert main(["--root", str(repo.root), "install", "--agent", "agy"]) == 0
    assert asked and install.state(skill, repo.agents["agy"]).kind == "copy"


def test_present_requirement_installs_silently(repo, monkeypatch):
    _require(repo, "python")
    (skill,) = build.discover(repo)
    build.write(repo, skill)
    monkeypatch.setattr("skillkit.cli._ask", lambda q: pytest.fail("asked"))
    assert main(["--root", str(repo.root), "install"]) == 0
    assert install.state(skill, repo.agents["agy"]).kind == "copy"
