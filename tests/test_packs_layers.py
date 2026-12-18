"""Layered packs: additions from an ``extends`` repo, rule ids, and project overrides."""

from dataclasses import dataclass
from pathlib import Path

from pbrain import check, packs
from pbrain.config import _section, load

ROOT = Path(__file__).resolve().parents[1]
BASE = "---\ntitle: Base\nsummary: Base rules.\nwhen: doing base work\n---\n"


def read(root, name):
    return (root / name).read_text(encoding="utf-8")


def project(root, helpers, toml_tail="", extends=("shared",), use=("base",)):
    """A project whose ``shared`` extends repo holds a pack ``base`` with two rules."""
    helpers.write(
        root,
        "shared/packs/base.md",
        BASE + "- Measure first,\n  then change. {#measure}\n- Keep it short.\n",
    )
    names = ", ".join(f'"{e}"' for e in extends)
    chosen = ", ".join(f'"{u}"' for u in use)
    helpers.write(
        root,
        "pbrain.toml",
        f'project = "demo"\nextends = [{names}]\n[check]\nruff = false\n'
        f"[packs]\nuse = [{chosen}]\n{toml_tail}",
    )
    helpers.write(root, "CLAUDE.md", "# Rules\n")
    return load(root)


OVERRIDE = (
    '\n[[packs.override]]\nrule = "base/measure"\naction = "replace"\n'
    'text = "Change, then measure."\nreason = "Benchmarks are cheap here."\n'
    'approved = "owner 2026-12-13"\n'
)


# ------------------------------------------------------------ backward compatibility


def test_this_repo_written_by_the_old_code_is_still_up_to_date():
    """The block and files the released pbrain wrote here come out byte for byte the same."""
    assert packs.outdated(load(ROOT)) == []


def test_pack_without_new_features_renders_its_body_verbatim(tmp_path, helpers):
    helpers.write(tmp_path, "shared/packs/plain.md", BASE + "- One {not an id}.\n- Two.\n")
    helpers.write(tmp_path, "pbrain.toml", 'extends = ["shared"]\n[packs]\nuse = ["plain"]\n')
    config = load(tmp_path)
    pack = packs.available(config)["plain"]
    assert pack.additions == () and pack.merge == "replace"
    assert packs.pack_file(config, pack).endswith(
        "# Base\n\nRead when doing base work.\n\n- One {not an id}.\n- Two.\n"
    )


def test_override_table_keeps_use_readable(tmp_path, helpers):
    config = project(tmp_path, helpers, OVERRIDE)
    assert config.packs.use == ("base",)
    assert config.packs.override[0]["rule"] == "base/measure"

    @dataclass(frozen=True)
    class OldPacksConfig:  # PacksConfig of pbrain 0.19, which knows no `override`
        use: tuple = ()
        dir: str = "docs/agent-rules"
        files: tuple = ()

    raw = {"use": ["base"], "override": [{"rule": "base/measure"}]}
    assert _section(OldPacksConfig, raw).use == ("base",)


def test_add_keeps_override_tables(tmp_path, helpers, run_cli):
    project(tmp_path, helpers, OVERRIDE)
    helpers.write(tmp_path, "shared/packs/other.md", BASE + "- Other.\n")
    code, _, err = run_cli("--root", tmp_path, "packs", "add", "other")
    assert code == 0, err
    config = load(tmp_path)
    assert config.packs.use == ("base", "other")
    assert config.packs.override[0]["reason"] == "Benchmarks are cheap here."


# ------------------------------------------------------------ merge: append


def test_append_adds_to_the_builtin_pack(tmp_path, helpers):
    helpers.write(tmp_path, "shared/packs/web.md", "---\nmerge: append\n---\n- Our CDN only.\n")
    helpers.write(tmp_path, "pbrain.toml", 'extends = ["shared"]\n[packs]\nuse = ["web"]\n')
    config = load(tmp_path)
    web = packs.available(config)["web"]
    builtin = packs.available(load(tmp_path / "none"))["web"]
    assert (web.title, web.when, web.source) == (builtin.title, builtin.when, packs.BUILTIN)
    assert web.additions == (("shared", "- Our CDN only."),)
    text = packs.pack_file(config, web)
    assert text.index(builtin.body) < text.index("## Additions (shared)") < text.index("Our CDN")
    packs.sync(config)
    assert "Our CDN only." in read(tmp_path, "docs/agent-rules/web.md")


def test_append_in_an_always_pack_goes_into_the_block(tmp_path, helpers):
    helpers.write(tmp_path, "shared/packs/core.md", "---\nmerge: append\n---\n- Ours too.\n")
    helpers.write(tmp_path, "pbrain.toml", 'extends = ["shared"]\n[packs]\nuse = ["core"]\n')
    config = load(tmp_path)
    packs.sync(config)
    text = read(tmp_path, "CLAUDE.md")
    assert "#### Additions (shared)\n\n- Ours too." in text
    assert "Every changed line must trace" in text


def test_additions_of_a_public_repo_do_not_name_the_private_share(tmp_path, helpers):
    helpers.write(tmp_path, "secret-kb/packs/web.md", "---\nmerge: append\n---\n- Extra.\n")
    helpers.write(
        tmp_path,
        "pbrain.toml",
        '[privacy]\npublic = true\n[packs]\nuse = ["web"]\n',
    )
    helpers.write(tmp_path, "pbrain.local.toml", 'extends = ["secret-kb"]\n')
    config = load(tmp_path)
    text = packs.pack_file(config, packs.available(config)["web"])
    assert "Additions (private share)" in text and "secret-kb" not in text


def test_appends_follow_the_extends_order(tmp_path, helpers):
    helpers.write(tmp_path, "one/packs/web.md", "---\nmerge: append\n---\n- From one.\n")
    helpers.write(tmp_path, "two/packs/web.md", "---\nmerge: append\n---\n- From two.\n")
    helpers.write(tmp_path, "pbrain.toml", 'extends = ["one", "two"]\n')
    web = packs.available(load(tmp_path))["web"]
    assert [source for source, _ in web.additions] == ["one", "two"]


def test_append_may_set_when_and_summary(tmp_path, helpers):
    helpers.write(
        tmp_path,
        "shared/packs/web.md",
        "---\nmerge: append\nwhen: any front-end change\n---\n- Extra.\n",
    )
    helpers.write(tmp_path, "pbrain.toml", 'extends = ["shared"]\n')
    assert packs.available(load(tmp_path))["web"].when == "any front-end change"


def test_append_without_a_base_is_reported_not_created(tmp_path, helpers, run_cli):
    helpers.write(tmp_path, "shared/packs/lonely.md", "---\nmerge: append\n---\n- Alone.\n")
    helpers.write(tmp_path, "pbrain.toml", 'extends = ["shared"]\n')
    config = load(tmp_path)
    assert "lonely" not in packs.available(config)
    assert any("nothing to append to" in note for _, note in packs.resolution_notes(config))
    _, out, _ = run_cli("--root", tmp_path, "packs", "list")
    assert "nothing to append to" in out


def test_a_pack_hidden_by_another_extends_repo_is_reported(tmp_path, helpers):
    helpers.write(tmp_path, "one/packs/web.md", BASE + "- One.\n")
    helpers.write(tmp_path, "two/packs/web.md", BASE + "- Two.\n")
    helpers.write(
        tmp_path,
        "pbrain.toml",
        'extends = ["one", "two"]\n[check]\nruff = false\n[packs]\nuse = ["web"]\n',
    )
    config = load(tmp_path)
    assert packs.available(config)["web"].body == "- One."
    notes = [note for name, note in packs.resolution_notes(config) if name == "web"]
    assert len(notes) == 1 and "two" in notes[0] and "one" in notes[0]
    packs.sync(config)
    _, warnings = check.run(config, [])
    assert any("packs:" in w and "two" in w for w in warnings)


def test_replacing_a_builtin_pack_is_not_reported(tmp_path, helpers):
    helpers.write(tmp_path, "shared/packs/web.md", BASE + "- Ours.\n")
    helpers.write(tmp_path, "pbrain.toml", 'extends = ["shared"]\n')
    assert packs.resolution_notes(load(tmp_path)) == []


# ------------------------------------------------------------ rule ids


def test_rule_ids_render_short_and_fingerprint_the_text(tmp_path, helpers):
    config = project(tmp_path, helpers)
    pack = packs.available(config)["base"]
    text = packs.pack_file(config, pack)
    assert "  then change. (#measure)\n" in text and "{#" not in text
    expected = packs.fingerprint("Measure first, then change.")
    assert packs.rule_fingerprint(config, "base/measure") == expected
    assert packs.rule_fingerprint(config, "base/none") is None
    assert packs.rule_fingerprint(config, "nope/measure") is None


def test_fingerprint_ignores_whitespace_and_the_marker_only(tmp_path, helpers):
    config = project(tmp_path, helpers)
    before = packs.rule_fingerprint(config, "base/measure")
    helpers.write(
        tmp_path, "shared/packs/base.md", BASE + "- Measure   first, then change.{#measure}\n"
    )
    assert packs.rule_fingerprint(config, "base/measure") == before
    helpers.write(tmp_path, "shared/packs/base.md", BASE + "- Measure twice. {#measure}\n")
    assert packs.rule_fingerprint(config, "base/measure") != before


def test_rules_of_additions_have_ids_too(tmp_path, helpers):
    helpers.write(tmp_path, "shared/packs/web.md", "---\nmerge: append\n---\n- Our CDN. {#cdn}\n")
    helpers.write(tmp_path, "pbrain.toml", 'extends = ["shared"]\n')
    assert packs.rule_fingerprint(load(tmp_path), "web/cdn") == packs.fingerprint("Our CDN.")


# ------------------------------------------------------------ overrides


def test_override_replaces_the_rule_with_its_reason(tmp_path, helpers):
    config = project(tmp_path, helpers, OVERRIDE)
    packs.sync(config)
    text = read(tmp_path, "docs/agent-rules/base.md")
    assert (
        "- ~~(#measure)~~ Project override: Change, then measure. "
        "(reason: Benchmarks are cheap here.)\n- Keep it short." in text
    )
    assert "Measure first" not in text


def test_drop_override(tmp_path, helpers):
    tail = '\n[[packs.override]]\nrule = "base/measure"\naction = "drop"\nreason = "No perf."\n'
    config = project(tmp_path, helpers, tail)
    packs.sync(config)
    text = read(tmp_path, "docs/agent-rules/base.md")
    assert "- ~~(#measure)~~ Not followed in this project (reason: No perf.)" in text


def test_unseen_override_is_drift_then_confirm_clears_it(tmp_path, helpers, run_cli):
    config = project(tmp_path, helpers, OVERRIDE)
    errors, warnings = packs.findings(config)
    assert errors == []
    assert [w for w in warnings if "DRIFT" in w and "base/measure" in w]
    code, out, err = run_cli("--root", tmp_path, "packs", "confirm", "base/measure")
    assert code == 0, err
    seen = packs.rule_fingerprint(config, "base/measure")
    assert seen in out
    config = load(tmp_path)
    assert config.packs.override[0]["seen"] == seen
    assert config.packs.override[0]["reason"] == "Benchmarks are cheap here."
    assert packs.findings(config) == ([], [])


def test_parent_rule_change_is_drift_until_confirmed(tmp_path, helpers, run_cli):
    project(tmp_path, helpers, OVERRIDE)
    run_cli("--root", tmp_path, "packs", "confirm", "base/measure")
    helpers.write(tmp_path, "shared/packs/base.md", BASE + "- Measure twice. {#measure}\n")
    config = load(tmp_path)
    _, warnings = packs.findings(config)
    assert any("changed since" in w for w in warnings)
    run_cli("--root", tmp_path, "packs", "confirm", "base/measure")
    config = load(tmp_path)
    assert packs.findings(config) == ([], [])
    assert config.packs.override[0]["seen"] == packs.fingerprint("Measure twice.")


def test_check_reports_override_errors_and_drift(tmp_path, helpers):
    config = project(tmp_path, helpers, OVERRIDE)
    packs.sync(config)
    errors, warnings = check.run(config, [])
    assert errors == []
    assert any(w.startswith("packs: override base/measure: DRIFT") for w in warnings)
    bad = '\n[[packs.override]]\nrule = "base/gone"\ntext = "x"\nreason = "y"\n'
    errors, _ = check.run(project(tmp_path, helpers, bad), [])
    assert any("base/gone" in e and "no rule" in e for e in errors)


def test_invalid_overrides(tmp_path, helpers):
    cases = {
        '\n[[packs.override]]\nrule = "measure"\nreason = "r"\ntext = "t"\n': "<pack>/<slug>",
        '\n[[packs.override]]\nrule = "base/measure"\ntext = "t"\n': "reason",
        '\n[[packs.override]]\nrule = "base/measure"\nreason = "r"\n': "text",
        '\n[[packs.override]]\nrule = "base/measure"\naction = "x"\nreason = "r"\n': "action",
        '\n[[packs.override]]\nrule = "other/measure"\nreason = "r"\ntext = "t"\n': "not chosen",
        OVERRIDE + OVERRIDE: "more than once",
    }
    for tail, word in cases.items():
        errors, _ = packs.findings(project(tmp_path, helpers, tail))
        assert any(word in e for e in errors), (word, errors)


def test_sync_with_an_invalid_override_writes_nothing(tmp_path, helpers):
    config = project(tmp_path, helpers)
    packs.sync(config)
    before = read(tmp_path, "docs/agent-rules/base.md")
    bad = '\n[[packs.override]]\nrule = "base/gone"\ntext = "x"\nreason = "y"\n'
    lines = packs.sync(project(tmp_path, helpers, bad))
    assert any("nothing written" in line for line in lines)
    assert read(tmp_path, "docs/agent-rules/base.md") == before


def test_confirm_refuses_unknown_rules_and_missing_overrides(tmp_path, helpers, run_cli):
    project(tmp_path, helpers, OVERRIDE)
    code, _, err = run_cli("--root", tmp_path, "packs", "confirm", "base/gone")
    assert code == 2 and "base/gone" in err
    helpers.write(tmp_path, "shared/packs/base.md", BASE + "- A. {#measure}\n- B. {#short}\n")
    code, _, err = run_cli("--root", tmp_path, "packs", "confirm", "base/short")
    assert code == 2 and "no [[packs.override]]" in err


def test_project_without_overrides_has_no_findings(tmp_path, helpers):
    assert packs.findings(project(tmp_path, helpers)) == ([], [])
