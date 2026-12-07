"""`pbrain privacy`: private terms stay out of a public repo, its messages and its history."""

import subprocess

import pytest

from pbrain import privacy, registry
from pbrain.check import run as run_check
from pbrain.config import load


def public_repo(tmp_path, helpers, extra=""):
    helpers.init_repo(tmp_path)
    helpers.write(
        tmp_path,
        "pbrain.toml",
        f'project = "open"\n[check]\nruff = false\n[privacy]\npublic = true\n{extra}',
    )
    return tmp_path


def terms_file(pbrain_home, text):
    (pbrain_home / privacy.TERMS_FILE).write_text(text, encoding="utf-8")


def test_term_matches_whole_words_with_any_separator():
    pattern = privacy.compile_term("acme-shop")
    for text in ("ACME-shop", "acme_shop", "acme shop", "acmeshop", "(acme-shop)"):
        assert pattern.search(text), text
    for text in ("acme-shopping", "xacme-shop", "acme-shop2"):
        assert not pattern.search(text), text


def test_parse_terms_comments_regex_and_replacement():
    terms = privacy.parse_terms(
        "# list\nacme-shop => shop-app  # shop\nre:10\\.1\\.\\d+\\.\\d+   # a host\nab\n  \n",
        "file",
    )
    assert [t.text for t in terms] == ["acme-shop", r"re:10\.1\.\d+\.\d+"]
    assert (
        terms[0].replacement == "shop-app" and terms[1].replacement == privacy.DEFAULT_REPLACEMENT
    )
    assert terms[1].pattern.search("host 10.1.2.3")


def test_terms_from_home_registry_and_extends_minus_own_and_allowed(tmp_path, helpers, pbrain_home):
    share = tmp_path / "share"
    share.mkdir()
    (share / privacy.TERMS_FILE).write_text("secret-sdk\n", encoding="utf-8")
    (tmp_path / "open").mkdir()
    root = public_repo(tmp_path / "open", helpers, 'allow = ["herdr"]\n')
    helpers.write(root, "pbrain.local.toml", f'extends = ["{share.as_posix()}"]\n')
    terms_file(pbrain_home, "acme-shop\nopen\nherdr\n")
    other = tmp_path / "billing-app"
    other.mkdir()
    (other / "pbrain.toml").write_text('project = "billing-app"\n', encoding="utf-8")
    registry.add(other)
    registry.add(root)
    names = {t.text for t in privacy.load_terms(load(root))}
    assert names == {"acme-shop", "secret-sdk", "billing-app"}


def test_local_config_extends_is_appended(tmp_path, helpers):
    root = public_repo(tmp_path, helpers, "")
    helpers.write(root, "pbrain.toml", 'extends = ["a"]\n' + (root / "pbrain.toml").read_text())
    helpers.write(root, "pbrain.local.toml", 'extends = ["b", "a"]\n')
    assert load(root).extends == ("a", "b")


def test_check_refuses_private_term_only_in_public_repo(tmp_path, helpers, pbrain_home):
    root = public_repo(tmp_path, helpers)
    terms_file(pbrain_home, "acme-shop\n")
    helpers.write(root, "docs/a.md", "Used by Acme_Shop since 2024.\n")
    errors, _ = run_check(load(root), ["docs/a.md"])
    assert any("privacy: docs/a.md:1:" in e and "acme-shop" not in e for e in errors)
    helpers.write(root, "pbrain.toml", 'project = "open"\n[check]\nruff = false\n')
    errors, _ = run_check(load(root), ["docs/a.md"])
    assert not [e for e in errors if e.startswith("privacy")]


def test_check_warns_when_public_repo_knows_no_terms(tmp_path, helpers):
    root = public_repo(tmp_path, helpers)
    helpers.write(root, "docs/a.md", "hello\n")
    _, warnings = run_check(load(root), ["docs/a.md"])
    assert any(w.startswith("privacy: public repo but no private terms") for w in warnings)


def test_private_term_in_file_path_is_reported(tmp_path, helpers, pbrain_home):
    root = public_repo(tmp_path, helpers)
    terms_file(pbrain_home, "acme-shop\n")
    helpers.write(root, "adapters/acme_shop.py", "x = 1\n")
    hits = privacy.scan_files(load(root), ["adapters/acme_shop.py"], privacy.load_terms(load(root)))
    assert [h.where for h in hits] == ["<path>"]


def test_history_scan_finds_removed_content_paths_and_messages(tmp_path, helpers, pbrain_home):
    root = public_repo(tmp_path, helpers)
    terms_file(pbrain_home, "acme-shop\n")
    helpers.write(root, "notes/acme-shop.md", "for acme-shop\n")
    helpers.git(root, "add", "-A")
    helpers.git(root, "commit", "-q", "-m", "add acme-shop notes")
    helpers.git(root, "rm", "-q", "notes/acme-shop.md")
    helpers.git(root, "commit", "-q", "-m", "remove")
    config = load(root)
    terms = privacy.load_terms(config)
    assert privacy.scan_files(config, privacy.tracked_files(config), terms) == []
    wheres = {h.where.split("@")[0] for h in privacy.scan_history(config, terms)}
    assert "<path>" in wheres and "notes/acme-shop.md" in wheres
    assert any(w.startswith("<commit message") for w in wheres)


def test_msg_command_and_replacements(tmp_path, helpers, pbrain_home, run_cli):
    root = public_repo(tmp_path, helpers)
    terms_file(pbrain_home, "acme-shop => shop-app\n")
    msg = root / "MSG"
    msg.write_text("fix acme-shop login\n# acme-shop in a comment is ignored\n", encoding="utf-8")
    code, out, _ = run_cli("--root", root, "privacy", "msg", str(msg))
    assert code == 1 and "1 hit(s)" in out
    msg.write_text("fix login\n# acme-shop\n", encoding="utf-8")
    code, _, _ = run_cli("--root", root, "privacy", "msg", str(msg))
    assert code == 0
    code, out, _ = run_cli("--root", root, "privacy", "replacements")
    assert code == 0 and out.startswith("regex:(?i)") and out.strip().endswith("==>shop-app")


def test_init_public_marks_repo_and_keeps_extends_local(tmp_path, helpers, run_cli):
    helpers.init_repo(tmp_path)
    helpers.write(tmp_path, "pbrain.toml", 'project = "open"\n')
    share = tmp_path.parent / f"{tmp_path.name}-share"
    share.mkdir()
    code, out, _ = run_cli("--root", tmp_path, "init", "--public", "--extends", str(share))
    assert code == 0, out
    config = load(tmp_path)
    assert config.privacy.public and str(share) in config.extends
    assert "extends" not in (tmp_path / "pbrain.toml").read_text(encoding="utf-8").replace(
        "# extends", ""
    )
    assert "pbrain.local.toml" in (tmp_path / ".gitignore").read_text(encoding="utf-8")
    assert "privacy msg" in (tmp_path / ".git" / "hooks" / "commit-msg").read_text(encoding="utf-8")


def staged_repo(tmp_path, helpers, pbrain_home, folder=""):
    """Public project in ``folder`` of a git repo, its config committed, one private term known."""
    helpers.init_repo(tmp_path)
    root = tmp_path / folder
    helpers.write(
        root, "pbrain.toml", 'project = "open"\n[check]\nruff = false\n[privacy]\npublic = true\n'
    )
    helpers.commit_all(tmp_path)
    terms_file(pbrain_home, "acme-shop\n")
    return root


@pytest.mark.parametrize("name", ["docs/a.md", "docs/ghi chú.md"])
def test_staged_check_reads_the_index_not_the_working_copy(
    tmp_path, helpers, pbrain_home, run_cli, name
):
    root = staged_repo(tmp_path, helpers, pbrain_home)
    helpers.write(root, name, "for acme-shop\n")
    helpers.git(root, "add", "-A")
    helpers.write(root, name, "clean\n")
    code, out, _ = run_cli("--root", root, "check", "--staged")
    assert code == 1 and f"privacy: {name}:1:" in out
    (root / name).unlink()
    code, out, _ = run_cli("--root", root, "check", "--staged")
    assert code == 1 and f"privacy: {name}:1:" in out
    code, out, _ = run_cli("--root", root, "check", "--staged", "--all")
    assert code == 1 and f"privacy: {name}:1:" in out
    code, out, _ = run_cli("--root", root, "check", "--staged", f"./{name}")
    assert code == 1 and f"privacy: ./{name}:1:" in out


def test_staged_check_ignores_terms_that_are_not_staged(tmp_path, helpers, pbrain_home, run_cli):
    root = staged_repo(tmp_path, helpers, pbrain_home)
    helpers.write(root, "a.md", "clean\n")
    helpers.write(root, "b.bin", "\0acme-shop\n")
    helpers.git(root, "add", "-A")
    helpers.write(root, "a.md", "for acme-shop\n")
    code, out, _ = run_cli("--root", root, "check", "--staged")
    assert code == 0, out
    code, out, _ = run_cli("--root", root, "check")
    assert code == 1 and "privacy: a.md:1:" in out


def test_staged_check_scans_renamed_and_non_utf8_files(tmp_path, helpers, pbrain_home, run_cli):
    root = staged_repo(tmp_path, helpers, pbrain_home)
    helpers.write(root, "old.md", "one\ntwo\nthree\nfour\n")
    helpers.commit_all(root)
    helpers.git(root, "mv", "old.md", "new.md")
    helpers.write(root, "new.md", "one\ntwo\nthree\nfour\nacme-shop\n")
    (root / "latin.txt").write_bytes(b"caf\xe9 acme-shop\n")
    helpers.git(root, "add", "-A")
    helpers.write(root, "new.md", "clean\n")
    helpers.write(root, "latin.txt", "clean\n")
    code, out, _ = run_cli("--root", root, "check", "--staged")
    assert code == 1
    assert "privacy: new.md:5:" in out and "privacy: latin.txt:1:" in out


@pytest.mark.parametrize("staged", [False, True])
def test_check_scans_changed_files_of_a_project_in_a_subfolder(
    tmp_path, helpers, pbrain_home, run_cli, staged
):
    root = staged_repo(tmp_path, helpers, pbrain_home, "app")
    helpers.write(root, "docs/a.md", "clean\n")
    helpers.commit_all(tmp_path)
    helpers.write(root, "docs/a.md", "for acme-shop\n")
    flags = []
    if staged:
        helpers.git(root, "add", "-A")
        helpers.write(root, "docs/a.md", "clean\n")
        flags = ["--staged"]
    code, out, _ = run_cli("--root", root, "check", *flags)
    assert code == 1 and "privacy: docs/a.md:1:" in out


@pytest.mark.parametrize(
    "broken, output",
    [
        ("ls-files", None),
        ("cat-file", None),
        ("cat-file", lambda sha: sha + b" missing\n"),
        ("cat-file", lambda sha: b""),
        ("cat-file", lambda sha: sha + b" blob 99\nfor"),
        ("cat-file", lambda sha: sha + b" blob"),
    ],
    ids=["ls-files fails", "cat-file fails", "missing blob", "no output", "short blob", "cut"],
)
def test_staged_check_fails_when_the_index_cannot_be_read(
    tmp_path, helpers, pbrain_home, monkeypatch, broken, output
):
    root = staged_repo(tmp_path, helpers, pbrain_home)
    helpers.write(root, "a.md", "for acme-shop\n")
    helpers.git(root, "add", "-A")
    real = subprocess.run

    def run(command, *args, **kwargs):
        if broken not in command or (broken == "ls-files" and "-s" not in command):
            return real(command, *args, **kwargs)
        if output is None:
            return subprocess.CompletedProcess(command, 128, b"", b"fatal: broken\n")
        sha = kwargs["input"].split()[0]
        return subprocess.CompletedProcess(command, 0, output(sha), b"")

    monkeypatch.setattr(privacy.subprocess, "run", run)
    errors, _ = privacy.check_lines(load(root), ["a.md"], staged=True)
    assert len(errors) == 1 and errors[0].startswith("privacy: staged content was not scanned")
