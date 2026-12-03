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
