import json

import pytest

from pbrain import init
from pbrain.config import load


def tree(root):
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if ".git" not in p.parts)


def test_no_flags_only_reports(tmp_path, run_cli):
    code, out, _ = run_cli("--root", tmp_path, "init")
    assert code == 0
    assert "missing" in out
    assert tree(tmp_path) == []


def test_all_creates_everything(tmp_path, run_cli, helpers):
    helpers.init_repo(tmp_path)
    code, _, _ = run_cli("--root", tmp_path, "init", "--all")
    assert code == 0
    for name in (
        "pbrain.toml",
        "docs/wiki/SCHEMA.md",
        "docs/wiki/index.md",
        "docs/wiki/log.md",
        ".claude/hooks/pbrain_run.py",
        ".claude/settings.json",
        ".codex/hooks.json",
        ".codex/hooks/pbrain_run.py",
        ".git/hooks/pre-commit",
    ):
        assert (tmp_path / name).is_file(), name
    settings = json.loads((tmp_path / ".claude/settings.json").read_text(encoding="utf-8"))
    assert set(settings["hooks"]) == {"PreToolUse", "PostToolUse", "SessionStart", "Stop"}
    assert settings["hooks"]["PostToolUse"][0]["matcher"] == "Write|Edit|MultiEdit"
    assert "hook post-tool-use" in settings["hooks"]["PostToolUse"][0]["hooks"][0]["command"]
    assert settings["hooks"]["PreToolUse"][0]["matcher"] == "Write|Edit|MultiEdit"


def test_all_is_idempotent(tmp_path, run_cli, helpers):
    helpers.init_repo(tmp_path)
    run_cli("--root", tmp_path, "init", "--all")
    files = [
        "pbrain.toml",
        ".claude/settings.json",
        ".claude/hooks/pbrain_run.py",
        ".git/hooks/pre-commit",
        "docs/wiki/SCHEMA.md",
    ]
    first = {f: (tmp_path / f).read_bytes() for f in files}
    names = tree(tmp_path)
    run_cli("--root", tmp_path, "init", "--all")
    assert {f: (tmp_path / f).read_bytes() for f in files} == first
    assert tree(tmp_path) == names
    settings = json.loads((tmp_path / ".claude/settings.json").read_text(encoding="utf-8"))
    assert all(len(groups) == 1 for groups in settings["hooks"].values())


def test_existing_settings_are_preserved(tmp_path, run_cli):
    settings = {
        "model": "x",
        "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo hi"}]}]},
    }
    path = tmp_path / ".claude/settings.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(settings), encoding="utf-8")
    run_cli("--root", tmp_path, "init", "--hooks")
    result = json.loads(path.read_text(encoding="utf-8"))
    assert result["model"] == "x"
    commands = [h["command"] for g in result["hooks"]["Stop"] for h in g["hooks"]]
    assert commands[0] == "echo hi"
    assert len(commands) == 2
    assert "PreToolUse" in result["hooks"] and "SessionStart" in result["hooks"]


def test_invalid_settings_json_is_not_overwritten(tmp_path, run_cli):
    path = tmp_path / ".claude/settings.json"
    path.parent.mkdir(parents=True)
    path.write_text("{ not json", encoding="utf-8")
    code, out, _ = run_cli("--root", tmp_path, "init", "--hooks")
    assert code == 0
    assert path.read_text(encoding="utf-8") == "{ not json"
    assert "skipped" in out


def test_pre_commit_created_when_missing(tmp_path, helpers):
    helpers.init_repo(tmp_path)
    init.install_pre_commit(load(tmp_path))
    text = (tmp_path / ".git/hooks/pre-commit").read_text(encoding="utf-8")
    assert text.startswith("#!")
    assert init.HOOK_START in text and "check --staged" in text


def test_pre_commit_without_git_is_skipped(tmp_path):
    (tmp_path / "pbrain.toml").write_text("", encoding="utf-8")
    assert init.install_pre_commit(load(tmp_path)).startswith("skipped")


def test_pre_commit_block_inserted_after_shebang(tmp_path, helpers):
    helpers.init_repo(tmp_path)
    path = tmp_path / ".git/hooks/pre-commit"
    path.write_text("#!/bin/sh\necho first\necho second\n", encoding="utf-8")
    cfg = load(tmp_path)
    init.install_pre_commit(cfg)
    lines = path.read_text(encoding="utf-8").split("\n")
    assert lines[0] == "#!/bin/sh"
    assert lines[1] == init.HOOK_START
    assert lines[lines.index(init.HOOK_END) + 1 :][:2] == ["echo first", "echo second"]
    once = path.read_text(encoding="utf-8")
    init.install_pre_commit(cfg)
    assert path.read_text(encoding="utf-8") == once
    assert once.count(init.HOOK_START) == 1


def test_rules_file_created(tmp_path, run_cli):
    run_cli("--root", tmp_path, "init", "--rules", "CLAUDE.md")
    text = (tmp_path / "CLAUDE.md").read_text(encoding="utf-8")
    assert text.startswith(init.MARK_START)
    assert text.rstrip().endswith(init.MARK_END)
    assert "docs/wiki/index.md" in text


def test_rules_appended_to_existing_content(tmp_path, run_cli):
    (tmp_path / "CLAUDE.md").write_text("# Mine\n\nKeep this.\n", encoding="utf-8")
    run_cli("--root", tmp_path, "init", "--rules", "CLAUDE.md")
    text = (tmp_path / "CLAUDE.md").read_text(encoding="utf-8")
    assert text.startswith("# Mine\n\nKeep this.\n")
    assert text.index(init.MARK_START) > text.index("Keep this.")


def test_rules_rerun_replaces_only_marked_block(tmp_path, run_cli):
    path = tmp_path / "CLAUDE.md"
    path.write_text(
        f"before\n{init.MARK_START}\nOLD RULES\n{init.MARK_END}\nafter\n", encoding="utf-8"
    )
    run_cli("--root", tmp_path, "init", "--rules", "CLAUDE.md")
    result = path.read_text(encoding="utf-8")
    assert result.startswith("before\n") and result.endswith("\nafter\n")
    assert "OLD RULES" not in result
    assert result.count(init.MARK_START) == 1
    run_cli("--root", tmp_path, "init", "--rules", "CLAUDE.md")
    assert path.read_text(encoding="utf-8") == result


def test_fresh_wiki_passes_lint(tmp_path, run_cli):
    run_cli("--root", tmp_path, "init", "--wiki")
    code, out, _ = run_cli("--root", tmp_path, "wiki", "lint")
    assert code == 0
    assert "0 errors" in out
    assert "ERROR" not in out


def test_custom_sections_flow_into_schema(tmp_path):
    (tmp_path / "pbrain.toml").write_text('[wiki]\nsections = ["## Why", "## Now"]\n')
    init.install_wiki(load(tmp_path))
    schema = (tmp_path / "docs/wiki/SCHEMA.md").read_text(encoding="utf-8")
    assert "`## Why`" in schema and "`## Now`" in schema


# --- init --extends / interactive prompt -------------------------------------------------


SHARED_TOML = (
    'project = "shared"\n[wiki]\ndir = "wiki"\n'
    'sections = ["## Ý định", "## Thực tế"]\nmax_lines = 60\n[cases]\ndir = "wiki/cases"\n'
)


def make_shared(tmp_path, helpers, schema=True):
    shared = tmp_path / "shared"
    helpers.write(shared, "pbrain.toml", SHARED_TOML)
    if schema:
        helpers.write(shared, "wiki/SCHEMA.md", "# Shared schema\n")
    helpers.write(shared, "review_projects.txt", "# roots\n")
    return shared


def test_extends_creates_config_with_shared_defaults(tmp_path, run_cli, helpers):
    shared = make_shared(tmp_path, helpers)
    app = tmp_path / "app"
    app.mkdir()
    code, out, _ = run_cli("--root", app, "init", "--extends", shared, "--no-extends")
    assert code == 0
    config = load(app)
    assert config.extends == (str(shared),)
    assert config.wiki.sections == ("## Ý định", "## Thực tế")
    assert config.wiki.max_lines == 60
    assert config.wiki.dir == "docs/wiki"
    assert config.cases.dir == "docs/wiki/cases"
    assert "review_projects.txt" in out and str(app) in out
    assert not (app / "docs").exists()  # only the config step ran


def test_extends_with_all_copies_shared_schema(tmp_path, run_cli, helpers):
    shared = make_shared(tmp_path, helpers)
    app = tmp_path / "app"
    app.mkdir()
    helpers.init_repo(app)
    run_cli("--root", app, "init", "--all", "--extends", shared)
    assert (app / "docs/wiki/SCHEMA.md").read_text(encoding="utf-8") == "# Shared schema\n"


def test_extends_never_overwrites_existing_config(tmp_path, run_cli, helpers):
    shared = make_shared(tmp_path, helpers)
    app = tmp_path / "app"
    original = 'project = "mine"\n\n[wiki]\ndir = "notes"\nsections = ["## A"]\n'
    helpers.write(app, "pbrain.toml", original)
    run_cli("--root", app, "init", "--extends", shared)
    config = load(app)
    assert config.extends == (str(shared),)
    assert config.wiki.sections == ("## A",)  # kept
    assert config.wiki.dir == "notes"
    assert config.wiki.max_lines == 60  # missing key filled in
    assert config.cases.dir == "notes/cases"
    text = (app / "pbrain.toml").read_text(encoding="utf-8")
    assert 'project = "mine"' in text and text.count("sections") == 1


def test_extends_keeps_existing_extends_and_is_idempotent(tmp_path, run_cli, helpers):
    shared = make_shared(tmp_path, helpers)
    app = tmp_path / "app"
    helpers.write(app, "pbrain.toml", 'extends = ["elsewhere"]\n')
    _, out, _ = run_cli("--root", app, "init", "--extends", shared)
    assert load(app).extends == ("elsewhere",)
    assert "by hand" in out
    run_cli("--root", app, "init", "--extends", shared)
    first = (app / "pbrain.toml").read_bytes()
    run_cli("--root", app, "init", "--extends", shared)
    assert (app / "pbrain.toml").read_bytes() == first


def test_extends_unavailable_repo_still_writes_extends(tmp_path, run_cli, helpers):
    app = tmp_path / "app"
    app.mkdir()
    code, out, _ = run_cli("--root", app, "init", "--extends", tmp_path / "nope")
    assert code == 0
    assert len(load(app).extends) == 1
    assert "not available" in out


def test_no_tty_never_prompts(tmp_path, run_cli, monkeypatch):
    def boom(*_a):
        raise AssertionError("must not prompt")

    monkeypatch.setattr("builtins.input", boom)
    app = tmp_path / "app"
    app.mkdir()
    code, _, _ = run_cli("--root", app, "init", "--config")  # pytest: stdin is not a TTY
    assert code == 0 and load(app).extends == ()


def test_tty_prompt_links_repo(tmp_path, run_cli, helpers, monkeypatch):
    shared = make_shared(tmp_path, helpers)
    monkeypatch.setattr(init, "_interactive", lambda: True)
    monkeypatch.setattr("builtins.input", lambda *_a: str(shared))
    app = tmp_path / "app"
    app.mkdir()
    run_cli("--root", app, "init", "--config")
    assert load(app).extends == (str(shared),)


def test_tty_prompt_skippable_and_disabled_by_flag(tmp_path, run_cli, monkeypatch):
    monkeypatch.setattr(init, "_interactive", lambda: True)
    app = tmp_path / "app"
    app.mkdir()
    monkeypatch.setattr("builtins.input", lambda *_a: "")
    run_cli("--root", app, "init", "--config")
    assert load(app).extends == ()
    monkeypatch.setattr("builtins.input", lambda *_a: (_ for _ in ()).throw(AssertionError))
    run_cli("--root", app, "init", "--all", "--no-extends")
    assert load(app).extends == ()


def test_ci_env_is_not_interactive(monkeypatch):
    monkeypatch.setenv("CI", "1")
    assert init._interactive() is False


def _make_python_project(root, helpers):
    helpers.init_repo(root)
    (root / "myapp").mkdir()
    (root / "myapp" / "__init__.py").write_text("", encoding="utf-8")
    (root / "tests").mkdir()
    (root / "CLAUDE.md").write_text("# Rules\n", encoding="utf-8")


def test_detect_finds_roots_rules_and_git(tmp_path, helpers):
    _make_python_project(tmp_path, helpers)
    facts = init.detect(tmp_path)
    assert facts["roots"] == ["myapp"]
    assert facts["rules"] == "CLAUDE.md"
    assert facts["git"] is True


def test_yes_takes_every_default_without_asking(tmp_path, run_cli, helpers, monkeypatch):
    _make_python_project(tmp_path, helpers)
    monkeypatch.setattr("builtins.input", lambda *_: (_ for _ in ()).throw(AssertionError("asked")))
    code, _, _ = run_cli("--root", tmp_path, "init", "--yes")
    assert code == 0
    for name in (
        "pbrain.toml",
        "docs/wiki/index.md",
        ".claude/settings.json",
        ".git/hooks/pre-commit",
    ):
        assert (tmp_path / name).is_file(), name
    assert 'roots = ["myapp"]' in (tmp_path / "pbrain.toml").read_text(encoding="utf-8")
    assert init.MARK_START in (tmp_path / "CLAUDE.md").read_text(encoding="utf-8")


def test_wizard_enter_accepts_and_n_declines(tmp_path, run_cli, helpers, monkeypatch):
    _make_python_project(tmp_path, helpers)
    monkeypatch.setattr(init, "_interactive", lambda: True)
    # config=Enter, roots=Enter, wiki=Enter, hooks=n, pre-commit=Enter, rules=n, extends=Enter,
    # packs=Enter
    answers = iter(["", "", "", "n", "", "n", "", ""])
    monkeypatch.setattr("builtins.input", lambda *_: next(answers))
    code, _, _ = run_cli("--root", tmp_path, "init")
    assert code == 0
    assert (tmp_path / "pbrain.toml").is_file()
    assert (tmp_path / "docs/wiki/SCHEMA.md").is_file()
    assert (tmp_path / ".git/hooks/pre-commit").is_file()
    assert not (tmp_path / ".claude").exists()
    assert init.MARK_START not in (tmp_path / "CLAUDE.md").read_text(encoding="utf-8")


def test_wizard_custom_roots(tmp_path, run_cli, helpers, monkeypatch):
    _make_python_project(tmp_path, helpers)
    monkeypatch.setattr(init, "_interactive", lambda: True)
    answers = iter(["", "app, lib", "n", "n", "n", "n", "", ""])
    monkeypatch.setattr("builtins.input", lambda *_: next(answers))
    run_cli("--root", tmp_path, "init")
    assert 'roots = ["app", "lib"]' in (tmp_path / "pbrain.toml").read_text(encoding="utf-8")


def _with_docs(root, helpers):
    _make_python_project(root, helpers)
    helpers.write(root, "docs/billing.md", "Refunds above the limit need a manager.\n")


def test_wizard_asks_to_onboard_when_docs_exist(tmp_path, run_cli, helpers, monkeypatch):
    _with_docs(tmp_path, helpers)
    monkeypatch.setattr(init, "_interactive", lambda: True)
    asked = []

    def answer(question=""):
        asked.append(question)
        return ""  # Enter everywhere: onboarding defaults to yes when there are documents

    monkeypatch.setattr("builtins.input", answer)
    code, out, _ = run_cli("--root", tmp_path, "init")
    assert code == 0
    assert any("Seed the wiki" in q and "1 document" in q for q in asked)
    assert (tmp_path / ".pbrain/onboard/pending").is_file()
    assert "planned  onboarding" in out


def test_wizard_does_not_ask_without_docs(tmp_path, run_cli, helpers, monkeypatch):
    _make_python_project(tmp_path, helpers)  # only CLAUDE.md: agent rules are not documents
    monkeypatch.setattr(init, "_interactive", lambda: True)
    asked = []
    monkeypatch.setattr("builtins.input", lambda q="": asked.append(q) or "")
    run_cli("--root", tmp_path, "init")
    assert not any("Seed the wiki" in q for q in asked)
    assert not (tmp_path / ".pbrain/onboard/pending").exists()


def test_onboard_flag_and_yes(tmp_path, run_cli, helpers):
    _with_docs(tmp_path, helpers)
    code, out, _ = run_cli("--root", tmp_path, "init", "--wiki")
    assert "pbrain init --onboard" in out  # hint only, nothing planned
    assert not (tmp_path / ".pbrain/onboard/pending").exists()
    code, out, _ = run_cli("--root", tmp_path, "init", "--onboard")
    assert code == 0 and (tmp_path / ".pbrain/onboard/pending").is_file()
    other = tmp_path / "other"
    other.mkdir()
    _with_docs(other, helpers)
    run_cli("--root", other, "init", "--yes")
    assert (other / ".pbrain/onboard/pending").is_file()


def test_onboard_skipped_when_wiki_has_pages(project, run_cli, helpers):
    helpers.write(project, "docs/billing.md", "Refunds above the limit need a manager.\n")
    _, out, _ = run_cli("--root", project, "init", "--onboard")
    assert "skipped  onboarding" in out
    assert not (project / ".pbrain/onboard/pending").exists()


def test_hooks_installs_agy_hooks_and_preserves_existing(tmp_path, run_cli):
    hooks_path = tmp_path / ".agents/hooks.json"
    hooks_path.parent.mkdir(parents=True)
    hooks_path.write_text(json.dumps({"other-hook": {"SessionStart": []}}), encoding="utf-8")
    code, _, _ = run_cli("--root", tmp_path, "init", "--hooks")
    assert code == 0
    assert (tmp_path / ".agents/hooks/pbrain_run.py").is_file()
    data = json.loads(hooks_path.read_text(encoding="utf-8"))
    assert "other-hook" in data
    assert set(data["pbrain"]) == {"PreToolUse", "PostToolUse", "SessionStart", "Stop"}
    assert "write_file" in data["pbrain"]["PreToolUse"][0]["matcher"]
    post = data["pbrain"]["PostToolUse"][0]
    assert "write_file" in post["matcher"]
    assert post["hooks"][0]["command"].endswith("hook post-tool-use")


def test_hooks_upgrade_adds_only_post_tool_use(tmp_path, run_cli):
    run_cli("--root", tmp_path, "init", "--hooks")
    path = tmp_path / ".claude/settings.json"
    settings = json.loads(path.read_text(encoding="utf-8"))
    del settings["hooks"]["PostToolUse"]
    path.write_text(json.dumps(settings), encoding="utf-8")
    code, out, _ = run_cli("--root", tmp_path, "init", "--hooks")
    assert code == 0 and "updated  .claude/settings.json" in out
    result = json.loads(path.read_text(encoding="utf-8"))
    assert set(result["hooks"]) == {"PreToolUse", "PostToolUse", "SessionStart", "Stop"}
    assert all(len(groups) == 1 for groups in result["hooks"].values())


def test_detect_finds_gemini_md(tmp_path):
    (tmp_path / "GEMINI.md").write_text("# Rules\n", encoding="utf-8")
    assert init.detect(tmp_path)["rules"] == "GEMINI.md"


VI_TEXT = (
    "Hệ thống quản lý đơn hàng cho cửa hàng nhỏ. Người dùng đăng nhập, chọn sản phẩm, "
    "thanh toán và nhận hóa đơn qua thư điện tử. Quản trị viên có thể xuất báo cáo doanh thu "
    "theo ngày, theo tuần hoặc theo tháng; mọi thay đổi đều được ghi lại để đối chiếu sau này. "
) * 3
EN_TEXT = (
    "This service manages orders for a small shop. Users sign in, pick products, pay and "
    "receive an invoice by email. Administrators can export revenue reports by day or week. "
) * 3


def _docs(root, texts):
    (root / "docs").mkdir(exist_ok=True)
    for index, text in enumerate(texts):
        (root / "docs" / f"page{index}.md").write_text(text, encoding="utf-8")


def test_vietnamese_docs_set_wiki_lang(tmp_path, run_cli):
    _docs(tmp_path, [VI_TEXT, VI_TEXT, EN_TEXT])
    (tmp_path / "CLAUDE.md").write_text(EN_TEXT * 5, encoding="utf-8")
    code, out, _ = run_cli("--root", tmp_path, "init", "--config")
    assert code == 0
    assert 'lang = "vi"' in (tmp_path / "pbrain.toml").read_text(encoding="utf-8")
    assert load(tmp_path).wiki.lang == "vi"
    assert (
        "detected wiki language: vi (from 2 documents); change [wiki] lang in pbrain.toml if wrong"
        in out
    )


def test_no_dominant_language_writes_nothing(tmp_path, run_cli):
    _docs(tmp_path, [VI_TEXT, VI_TEXT, EN_TEXT, EN_TEXT, EN_TEXT])
    _, out, _ = run_cli("--root", tmp_path, "init", "--config")
    assert "lang =" not in (tmp_path / "pbrain.toml").read_text(encoding="utf-8")
    assert "detected wiki language" not in out


def test_english_docs_write_nothing(tmp_path, run_cli):
    _docs(tmp_path, [EN_TEXT, EN_TEXT, EN_TEXT])
    _, out, _ = run_cli("--root", tmp_path, "init", "--yes")
    assert "lang =" not in (tmp_path / "pbrain.toml").read_text(encoding="utf-8")
    assert "detected wiki language" not in out


def test_yes_takes_detected_language_and_skips_the_wiki_dir(tmp_path, run_cli):
    _docs(tmp_path, [VI_TEXT, VI_TEXT])
    wiki = tmp_path / "docs" / "wiki"
    wiki.mkdir()
    for index in range(5):
        (wiki / f"en{index}.md").write_text(EN_TEXT, encoding="utf-8")
    _, out, _ = run_cli("--root", tmp_path, "init", "--yes")
    assert load(tmp_path).wiki.lang == "vi"
    assert "detected wiki language: vi" in out


def test_existing_config_is_not_rewritten_or_probed(tmp_path, run_cli):
    _docs(tmp_path, [VI_TEXT, VI_TEXT])
    (tmp_path / "pbrain.toml").write_text('project = "x"\n', encoding="utf-8")
    _, out, _ = run_cli("--root", tmp_path, "init", "--config")
    assert (tmp_path / "pbrain.toml").read_text(encoding="utf-8") == 'project = "x"\n'
    assert "detected wiki language" not in out


def _venv(root):
    python = root / ".venv" / "Scripts" / "python.exe"
    python.parent.mkdir(parents=True)
    python.write_text("", encoding="utf-8")


def test_venv_without_pbrain_gets_a_note(tmp_path, monkeypatch):
    monkeypatch.delenv("PBRAIN_PYTHON", raising=False)
    _venv(tmp_path)
    monkeypatch.setattr(init.pyenv, "has_pbrain", lambda python: False)
    lines = init.hook_environment(tmp_path)
    note = next(line for line in lines if line.startswith("note"))
    assert ".venv has no pbrain" in note
    assert f"projectbrain@v{init.__version__}" in note


def test_venv_with_pbrain_gets_no_note(tmp_path, monkeypatch):
    monkeypatch.delenv("PBRAIN_PYTHON", raising=False)
    _venv(tmp_path)
    monkeypatch.setattr(init.pyenv, "has_pbrain", lambda python: True)
    assert not any(line.startswith("note") for line in init.hook_environment(tmp_path))


def test_pbrain_python_env_skips_the_probe(tmp_path, monkeypatch):
    monkeypatch.setenv("PBRAIN_PYTHON", "whatever")
    _venv(tmp_path)

    def boom(python):
        raise AssertionError("probed")

    monkeypatch.setattr(init.pyenv, "has_pbrain", boom)
    assert not any(line.startswith("note") for line in init.hook_environment(tmp_path))


def test_fresh_wiki_index_matches_sync_in_detected_language(tmp_path, run_cli):
    from pbrain import check, wikisync

    _docs(tmp_path, [VI_TEXT, VI_TEXT, VI_TEXT])
    code, out, _ = run_cli("--root", tmp_path, "init", "--yes", "--no-extends")
    assert code == 0, out
    config = load(tmp_path)
    assert config.wiki.lang == "vi"
    index = (config.wiki_dir / "index.md").read_text(encoding="utf-8")
    assert index == wikisync.render_index(config, wikisync.build(config))
    errors, _ = check.run(config, [], everything=True)
    assert not [e for e in errors if "index.md" in e]


def test_wizard_and_flag_choose_packs(tmp_path, run_cli, helpers, monkeypatch):
    _make_python_project(tmp_path, helpers)
    monkeypatch.setattr(init, "_interactive", lambda: True)
    asked = []

    def answer(question=""):
        asked.append(question)
        return "core, data-safety" if "working rules" in question else ""

    monkeypatch.setattr("builtins.input", answer)
    code, out, _ = run_cli("--root", tmp_path, "init")
    assert code == 0 and any("working rules" in q for q in asked)
    assert load(tmp_path).packs.use == ("core", "data-safety")
    assert "Every changed line must trace" in (tmp_path / "CLAUDE.md").read_text(encoding="utf-8")


def test_packs_flag_skips_unknown_names(tmp_path, run_cli, helpers):
    _make_python_project(tmp_path, helpers)
    code, out, _ = run_cli("--root", tmp_path, "init", "--config", "--packs", "nope")
    assert code == 0 and "skipped  packs" in out
    assert load(tmp_path).packs.use == ()


def test_codex_hooks_merge_and_stay_idempotent(tmp_path, run_cli, helpers):
    custom = {"hooks": [{"type": "command", "command": "echo custom"}]}
    stale = {"type": "command", "command": "python .codex/hooks/pbrain_run.py hook codex"}
    previous = {
        "Stop": [custom, {"hooks": [stale, stale]}],
        "PostToolUse": [{"matcher": "Write", "hooks": [stale, *custom["hooks"]]}],
    }
    path = helpers.write(
        tmp_path,
        ".codex/hooks.json",
        json.dumps({"description": "existing", "hooks": previous}),
    )
    code, _, _ = run_cli("--root", tmp_path, "init", "--hooks")
    assert code == 0
    installed = json.loads(path.read_text(encoding="utf-8"))
    hooks = installed["hooks"]
    assert installed["description"] == "existing"
    assert set(hooks) == {"SessionStart", "PostToolUse", "Stop"}
    assert hooks["Stop"][0] == custom
    assert "matcher" not in hooks["Stop"][1]
    assert len(hooks["Stop"]) == 2 and len(hooks["PostToolUse"]) == 2
    assert hooks["PostToolUse"][0] == {"matcher": "Write", **custom}
    assert hooks["PostToolUse"][1]["matcher"] == "^apply_patch$"
    assert "startup" in hooks["SessionStart"][0]["matcher"]
    for groups in hooks.values():
        handler, = groups[-1]["hooks"]
        assert handler["type"] == "command"
        assert "hook codex" in handler["command"]
        assert "hook codex" in handler["commandWindows"]
    first = path.read_bytes()
    code, out, _ = run_cli("--root", tmp_path, "init", "--hooks")
    assert code == 0 and "kept     .codex/hooks.json" in out
    assert path.read_bytes() == first


@pytest.mark.parametrize(
    "raw",
    [
        "{ not json",
        "[]",
        '{"hooks": null}',
        '{"hooks": {"Stop": null}}',
        '{"hooks": {"Stop": [null]}}',
        '{"hooks": {"Stop": [{"hooks": {}}]}}',
        '{"hooks": {"PreToolUse": "bad"}}',
        '{"hooks": {"Stop": [{"hooks": [42]}]}}',
        '{"hooks": {"Stop": [{"hooks": [{"type": "command", "command": {}}]}]}}',
        '{"hooks": {"Stop": [{"matcher": {}, "hooks": []}]}}',
    ],
)
def test_codex_invalid_hook_config_is_preserved(tmp_path, run_cli, helpers, raw):
    path = helpers.write(tmp_path, ".codex/hooks.json", raw)
    code, out, _ = run_cli("--root", tmp_path, "init", "--hooks")
    assert code == 0 and "skipped  .codex/hooks.json" in out
    assert path.read_text(encoding="utf-8") == raw
    assert not (tmp_path / ".codex/hooks/pbrain_run.py").exists()
    assert (tmp_path / ".claude/settings.json").is_file()
    assert (tmp_path / ".agents/hooks.json").is_file()
