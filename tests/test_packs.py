from pathlib import Path

import pytest

from pbrain import packs, rules
from pbrain.config import load

PROJECT_RULES = "# Rules\n\nOwn rule.\n"


def make(root, helpers):
    helpers.write(root, "pbrain.toml", 'project = "demo"\n[check]\nruff = false\n')
    helpers.write(root, "CLAUDE.md", PROJECT_RULES)
    return root


def read(root, name):
    return (root / name).read_text(encoding="utf-8")


def test_builtin_packs_are_complete(tmp_path):
    found = packs.available(load(tmp_path))
    wanted = {
        "core", "refactor-safe", "generalize", "data-safety", "web", "pdk", "sdk", "api",
        "test-speed", "dev-mode", "menu-registry",
    }
    assert wanted <= set(found)
    assert [n for n, p in found.items() if p.always] == ["core"]
    assert len(found["core"].body.splitlines()) <= 15


def test_builtin_packs_name_no_private_term(tmp_path, pbrain_home):
    """Built-in packs name no private project, host or customer.

    The terms are this machine's (`pbrain privacy terms`), never listed in the public repo; the test
    is skipped where none are known (CI).
    """
    import os

    from pbrain import privacy

    real_home = os.environ.get("PBRAIN_REAL_HOME") or str(Path.home() / ".pbrain")
    terms_file = Path(real_home) / privacy.TERMS_FILE
    if not terms_file.is_file():
        pytest.skip("no private terms on this machine")
    terms = privacy.parse_terms(terms_file.read_text(encoding="utf-8-sig"), str(terms_file))
    for pack in packs.available(load(tmp_path)).values():
        if pack.source != packs.BUILTIN:
            continue
        text = f"{pack.title}\n{pack.summary}\n{pack.when}\n{pack.body}"
        assert not privacy.find_hits(text, terms, pack.name), pack.name


def test_add_writes_block_and_files(tmp_path, run_cli, helpers):
    make(tmp_path, helpers)
    code, _, _ = run_cli("--root", tmp_path, "packs", "add", "core", "web")
    assert code == 0
    text = read(tmp_path, "CLAUDE.md")
    assert text.startswith(PROJECT_RULES)
    assert "Every changed line must trace" in text
    assert "(docs/agent-rules/web.md)" in text
    assert not (tmp_path / "docs/agent-rules/core.md").exists()
    assert "Modern Web Guidance" in read(tmp_path, "docs/agent-rules/web.md")
    assert load(tmp_path).packs.use == ("core", "web")
    assert load(tmp_path).project == "demo"
    code, out, _ = run_cli("--root", tmp_path, "packs", "sync", "--check")
    assert (code, out.strip()) == (0, "packs up to date")


def test_remove_cleans_up(tmp_path, run_cli, helpers):
    make(tmp_path, helpers)
    run_cli("--root", tmp_path, "packs", "add", "core", "web")
    run_cli("--root", tmp_path, "packs", "remove", "web", "core")
    assert read(tmp_path, "CLAUDE.md") == PROJECT_RULES
    assert not (tmp_path / "docs/agent-rules/web.md").exists()


def test_update_waits_for_sync(tmp_path, run_cli, helpers):
    make(tmp_path, helpers)
    helpers.write(tmp_path, "shared/packs/web.md", "---\ntitle: Ours\nwhen: web work\n---\n- v1\n")
    helpers.write(
        tmp_path,
        "pbrain.toml",
        'project = "demo"\nextends = ["shared"]\n[packs]\nuse = [\n  "web",\n]\n',
    )
    run_cli("--root", tmp_path, "packs", "sync")
    assert "- v1" in read(tmp_path, "docs/agent-rules/web.md")
    helpers.write(tmp_path, "shared/packs/web.md", "---\ntitle: Ours\nwhen: web work\n---\n- v2\n")
    config = load(tmp_path)
    assert packs.outdated(config) == ["docs/agent-rules/web.md"]
    assert "packs sync" in packs.reminder(config)
    assert "- v1" in read(tmp_path, "docs/agent-rules/web.md")
    run_cli("--root", tmp_path, "packs", "sync")
    assert "- v2" in read(tmp_path, "docs/agent-rules/web.md")


def test_hand_edit_is_kept(tmp_path, run_cli, helpers):
    make(tmp_path, helpers)
    run_cli("--root", tmp_path, "packs", "add", "web")
    path = tmp_path / "docs/agent-rules/web.md"
    path.write_text(read(tmp_path, "docs/agent-rules/web.md") + "mine\n", encoding="utf-8")
    _, out, _ = run_cli("--root", tmp_path, "packs", "sync")
    assert "edited by hand" in out and "mine" in path.read_text(encoding="utf-8")
    run_cli("--root", tmp_path, "packs", "sync", "--force")
    assert "mine" not in path.read_text(encoding="utf-8")


def test_newer_block_is_not_downgraded(tmp_path, run_cli, helpers):
    make(tmp_path, helpers)
    run_cli("--root", tmp_path, "packs", "add", "core")
    newer = read(tmp_path, "CLAUDE.md").replace(
        f"packs-version {packs.__version__}", "packs-version 999.0.0"
    )
    newer = newer.replace("Every changed line", "Each changed line")
    helpers.write(tmp_path, "CLAUDE.md", newer)
    assert packs.outdated(load(tmp_path)) == []
    run_cli("--root", tmp_path, "packs", "sync")
    assert read(tmp_path, "CLAUDE.md") == newer


def test_unknown_pack_writes_nothing(tmp_path, run_cli, helpers):
    make(tmp_path, helpers)
    code, _, err = run_cli("--root", tmp_path, "packs", "add", "nope")
    assert code == 2 and "nope" in err
    helpers.write(tmp_path, "pbrain.toml", '[packs]\nuse = ["core", "gone"]\n')
    assert "nothing written" in "\n".join(packs.sync(load(tmp_path)))
    assert read(tmp_path, "CLAUDE.md") == PROJECT_RULES


def test_block_is_not_a_section_of_the_rule_file(tmp_path, run_cli, helpers):
    make(tmp_path, helpers)
    run_cli("--root", tmp_path, "packs", "add", "core")
    lines = read(tmp_path, "CLAUDE.md").splitlines()
    assert [s["heading"] for s in rules.split_sections("CLAUDE.md", lines)] == ["Rules"]


@pytest.mark.parametrize(
    "table",
    [
        "[packs] # shared\nuse = []\n",
        "  [ packs ]\n  use = []\n",
        "[packs]\t# [x]\n",
    ],
)
def test_choice_is_saved_under_a_decorated_header(tmp_path, helpers, run_cli, table):
    helpers.write(tmp_path, "pbrain.toml", f'project = "demo"\n{table}')
    code, _, err = run_cli("--root", tmp_path, "packs", "add", "core")
    assert code == 0, err
    assert load(tmp_path).packs.use == ("core",)


def test_choice_never_writes_invalid_toml(tmp_path, helpers, run_cli):
    text = 'project = "demo"\npacks.files = ["CLAUDE.md"]\n'
    path = helpers.write(tmp_path, "pbrain.toml", text)
    code, _, err = run_cli("--root", tmp_path, "packs", "add", "core")
    assert code == 2 and "by hand" in err
    assert path.read_text(encoding="utf-8") == text
