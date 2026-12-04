"""The consumers registry: pins, installed versions, usages, drift, CLI and the check warning."""

import json
from pathlib import Path

from pbrain import check, consumers, registry
from pbrain.config import load


def make_project(helpers, root, name, files=None, config=""):
    root.mkdir(parents=True, exist_ok=True)
    helpers.init_repo(root)
    helpers.write(root, "pbrain.toml", f'project = "{name}"\n{config}[check]\nruff = false\n')
    for rel, text in (files or {}).items():
        helpers.write(root, rel, text)
    helpers.commit_all(root)
    registry.add(root)
    return root


def add_dist(root, name, version, top=None, direct_url=None, folder=".venv/Lib/site-packages"):
    info = root / folder / f"{name.replace('-', '_')}-{version}.dist-info"
    info.mkdir(parents=True)
    (info / "METADATA").write_text(
        f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n\nx\n"
    )
    if top:
        (info / "top_level.txt").write_text(top + "\n")
    if direct_url:
        (info / "direct_url.json").write_text(json.dumps(direct_url))


def source_repo(helpers, tmp_path, version="0.4.0"):
    return make_project(
        helpers,
        tmp_path / "kit-repo",
        "kit-repo",
        {
            "packages/ui-kit/pyproject.toml": (
                f'[project]\nname = "UI_Kit"\nversion = "{version}"\n'
            ),
            "packages/ui-kit/ui_kit/__init__.py": "",
            "packages/ui-kit/ui_kit/core.py": "import ui_kit\n",
        },
    )


def consumer_app(helpers, tmp_path, name="shop-app", **extra):
    files = {
        "requirements.txt": "-r base.txt\nui-kit>=0.3\n",
        "base.txt": "django\n",
        "app/views.py": "from ui_kit.widgets import Button\nimport ui_kit_extra\n",
        "app/templates/a.html": "{% static 'ui_kit/css/kit.css' %}\n",
        "app/settings.py": "INSTALLED_APPS = ['ui_kit']\n",
        "conftest.py": "",
        **extra,
    }
    return make_project(helpers, tmp_path / name, name, files)


# ------------------------------------------------------------------ pins


def test_parse_requirement_kinds():
    parse = consumers.parse_requirement
    assert parse("Ui_Kit[extra]>=0.7.0 ; python_version>'3.9'") == {
        "package": "ui-kit",
        "kind": "version",
        "spec": ">=0.7.0",
        "version": "",
    }
    assert parse("ui-kit==1.2.3  # pinned")["version"] == "1.2.3"
    tag = parse("ui-kit @ git+https://host/org/repo.git@hub-ui-v0.3.0#subdirectory=packages/ui")
    assert (tag["kind"], tag["spec"], tag["version"]) == ("git", "git tag hub-ui-v0.3.0", "0.3.0")
    sha = "a" * 40
    commit = parse(f"ui-kit @ git+ssh://git@host/org/repo.git@{sha}")
    assert commit["spec"] == f"git commit {sha[:12]}" and commit["version"] == ""
    edit = parse("-e ./libs/ui-kit#egg=ui_kit")
    assert (edit["package"], edit["kind"]) == ("ui-kit", "editable")
    assert parse("ui-kit @ file:///opt/ui")["kind"] == "path"
    assert parse("# comment") is None and parse("--index-url x") is None


def test_pins_from_requirements_include_and_pyproject(helpers, tmp_path):
    root = make_project(
        helpers,
        tmp_path / "p",
        "p",
        {
            "requirements.txt": "-r deps/base.txt\nrequests\n",
            "deps/base.txt": "ui-kit==0.2.0\n-r deps/deeper.txt\n",
            "deps/deeper.txt": "other-pkg\n",
            "pyproject.toml": (
                '[project]\nname = "p"\ndependencies = [\n  "ui-kit>=0.5",\n]\n'
                '[dependency-groups]\ndev = ["ui-kit-dev>=1"]\n'
                '[tool.uv.sources]\nui-kit = { git = "https://h/r.git", tag = "v0.6.0" }\n'
                'sdk = { path = "../sdk", editable = true }\n'
            ),
        },
    )
    pins = consumers.collect_pins(root, consumers.project_files(root))
    ui = {(p["file"], p["spec"]) for p in pins if p["package"] == "ui-kit"}
    assert ("deps/base.txt", "==0.2.0") in ui
    assert ("pyproject.toml", ">=0.5") in ui
    assert ("pyproject.toml", "git tag v0.6.0") in ui
    names = {p["package"] for p in pins}
    assert "other-pkg" not in names  # includes are followed one level only
    sdk = next(p for p in pins if p["package"] == "sdk")
    assert sdk["kind"] == "editable"
    dep = next(p for p in pins if p["spec"] == ">=0.5")
    assert dep["line"] == 4


# ------------------------------------------------------------------ installed


def test_installed_reads_dist_info_and_direct_url(tmp_path):
    root = tmp_path / "venv-proj"
    add_dist(root, "ui-kit", "0.3.0", top="ui_kit")
    add_dist(
        root,
        "sdk-x",
        "1.0",
        direct_url={"url": "file:///x", "dir_info": {"editable": True}},
        folder=".venv/lib/python3.12/site-packages",
    )
    add_dist(root, "git-lib", "2.0", direct_url={"vcs_info": {"commit_id": "abc123def456"}})
    found = consumers.installed(root, {"ui-kit", "sdk-x", "git-lib", "absent"})
    assert found["ui-kit"]["version"] == "0.3.0" and found["ui-kit"]["names"] == ["ui_kit"]
    assert found["sdk-x"]["editable"] is True
    assert found["git-lib"]["commit"] == "abc123def456"
    assert "absent" not in found


# ------------------------------------------------------------------ usages


def test_usage_matches_imports_not_substrings(helpers, tmp_path):
    root = consumer_app(helpers, tmp_path)
    result = consumers.usages(root, consumers.project_files(root), {"ui-kit": ["ui_kit"]}, {})
    top = {t["path"]: t["count"] for t in result["ui-kit"]["top"]}
    assert top["app/views.py"] == 1  # `import ui_kit_extra` does not count
    assert top["app/templates/a.html"] == 1  # static path
    assert top["app/settings.py"] == 1  # quoted app name
    assert result["ui-kit"]["files"] == 3 and result["ui-kit"]["matches"] == 3


def test_usage_ignores_names_in_comments(helpers, tmp_path):
    files = {
        "a.js": "/* built like ui_kit/search.js */\n// see ui_kit/x.js\nconst u = 'http://h//ui_kit/';\n",
        "b.html": "<!-- {% static 'ui_kit/old.css' %} -->\n{# 'ui_kit/x' #}\n",
        "c.py": "# import ui_kit\nx = 1  # import ui_kit stays: inline\n",
        "d.html": "{% static 'ui_kit/kit.css' %}\n",
    }
    root = make_project(helpers, tmp_path / "c", "c", files)
    got = consumers.usages(root, consumers.project_files(root), {"ui-kit": ["ui_kit"]}, {})
    top = {t["path"]: t["count"] for t in got["ui-kit"]["top"]}
    assert "b.html" not in top and top["d.html"] == 1
    assert top.get("a.js") == 1  # only the URL inside the string, not the two comments
    assert top.get("c.py") == 1  # inline `#` is kept: it may be inside a string


def test_strip_comments_keeps_urls():
    js = "const a = 'https://x/y'; // gone\nb(); /* gone */\n"
    assert consumers.strip_comments(js, ".js") == "const a = 'https://x/y'; \nb(); \n"
    assert consumers.strip_comments("# x\ny = 1\n", ".txt") == "# x\ny = 1\n"


def test_copy_marks_make_a_project_a_consumer(helpers, tmp_path):
    source_repo(helpers, tmp_path, version="0.5.0")
    make_project(
        helpers,
        tmp_path / "port-app",
        "port-app",
        {
            # split with `+` so that this file carries no mark itself (`ruff format` would join
            # adjacent literals)
            "web/combo.js": "/*\nported"
            + "-from: UI_Kit ui_kit/static/combo.js @0.4.0\n*/\nx();\n",
            "web/plain.css": "/* copied" + "-from: ui-kit */\n",
            "web/other.js": "// ported" + "-from: another-lib @1.0\n",
        },
    )
    report = consumers.collect(load(tmp_path / "kit-repo"), ["ui-kit"])["packages"][0]
    user = next(c for c in report["consumers"] if c["project"] == "port-app")
    copies = {c["path"]: c for c in user["usage"]["copies"]}
    assert set(copies) == {"web/combo.js", "web/plain.css"}
    assert copies["web/combo.js"]["from"] == "ui_kit/static/combo.js"
    combo = copies["web/combo.js"]
    assert (combo["version"], combo["status"]) == ("0.4.0", "behind")
    assert copies["web/plain.css"]["status"] == "unknown"
    assert copies["web/plain.css"]["from"] == ""  # the comment closer is not a source path
    assert user["usage"]["files"] == 0  # the mark itself is not a usage
    text = "\n".join(consumers._format_package(report))
    assert "copy:      web/combo.js <- ui_kit/static/combo.js @0.4.0 -> behind" in text


def test_strip_comments_keeps_comment_openers_inside_strings():
    html = "\n".join(
        [
            '<input accept="image/*">',
            "<link href=\"{% static 'ui_kit/kit.css' %}\">",
            "<style>/* x */</style>",
        ]
    )
    got = consumers.strip_comments(html, ".html")
    assert "ui_kit/kit.css" in got and "/* x */" not in got
    js = "const a = 'image/*'; const b = 'ui_kit/b.js'; /* gone */\n"
    got = consumers.strip_comments(js, ".js")
    assert "ui_kit/b.js" in got and "gone" not in got


def test_strip_comments_css_has_no_line_comments():
    css = ".a{background:url(//cdn.x/ui_kit/img.png)} /* gone */\n"
    assert consumers.strip_comments(css, ".css") == css.replace("/* gone */", "")


def test_strip_comments_line_comment_needs_boundary_and_no_string():
    js = "\n".join(
        [
            "const t = `//cdn/ui_kit/x.js`;",
            "const u = 'a // ui_kit/b';",
            "f(//cdn/ui_kit/y.js);",
            "x(); // gone",
        ]
    )
    got = consumers.strip_comments(js, ".js")
    assert "`//cdn/ui_kit/x.js`" in got and "'a // ui_kit/b'" in got
    assert "f(//cdn/ui_kit/y.js)" in got and "gone" not in got


def test_strip_comments_vue_strips_markup_and_script_comments():
    lines = ["<template><!-- ui_kit/a --><p/></template>", "<script>", "// ui_kit/b", "x()"]
    vue = "\n".join(lines + ["</script>"])
    got = consumers.strip_comments(vue, ".vue")
    assert "ui_kit" not in got and "<p/>" in got and "x()" in got


def test_copy_marks_are_case_insensitive_in_usages(helpers, tmp_path):
    files = {
        "a.js": "// Ported" + "-From: ui-kit @1.0\n",
        "b.css": "/* COPIED" + "-FROM: ui-kit */\n",
    }
    root = make_project(helpers, tmp_path / "ci", "ci", files)
    got = consumers.usages(root, consumers.project_files(root), {"ui-kit": ["ui_kit"]}, {})
    assert {c["path"] for c in got["ui-kit"]["copies"]} == {"a.js", "b.css"}


def test_copy_marks_exclude_comment_closers():
    head = "-from: ui-kit"
    for opener, closer in (("/* copied", "*/"), ("<!-- ported", "-->"), ("{# ported", "#}")):
        text = f"{opener}{head} {closer}"
        assert [m["from"] for m in consumers.copy_marks(text)] == [""]
    got = consumers.copy_marks("/* ported" + "-from: ui-kit a/b.js @0.4.0 */")
    assert got == [{"package": "ui-kit", "from": "a/b.js", "version": "0.4.0"}]


def test_no_file_in_this_repo_carries_a_copy_mark():
    root = Path(__file__).resolve().parent.parent
    found = []
    for rel in consumers.project_files(root):
        path = root / rel
        if path.suffix.lower() not in consumers.TEXT_SUFFIXES or not path.is_file():
            continue
        if path.stat().st_size > consumers.MAX_BYTES:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        found += [(rel, m["package"]) for m in consumers.copy_marks(text)]
    assert found == []


def test_markup_text_between_tags_is_never_a_string():
    html = "don't <!-- ui_kit/a --> it's {% static 'ui_kit/b.css' %}"
    got = consumers.strip_comments(html, ".html")
    assert "ui_kit/a" not in got and "ui_kit/b.css" in got


def test_markup_attribute_values_do_not_open_comments():
    html = (
        """<a title="<!-- not a comment" href="{% static 'ui_kit/a.css' %}">x</a>"""
        '<i data-x="/* nor this">y</i> <!-- gone ui_kit/c --> <b>ui_kit/d.js</b> <!-- end -->'
    )
    got = consumers.strip_comments(html, ".html")
    assert "ui_kit/a.css" in got and "ui_kit/d.js" in got and "ui_kit/c" not in got
    assert '"<!-- not a comment"' in got and '"/* nor this"' in got


def test_markup_style_and_script_content_is_stripped_after_apostrophe_text():
    html = (
        "it's text <style>/* ui_kit/s.css */ .a{}</style> don't "
        "<script>// ui_kit/j.js" + chr(10) + "f('ui_kit/k.js')</script>"
    )
    got = consumers.strip_comments(html, ".html")
    assert "ui_kit/s.css" not in got and ".a{}" in got
    assert "ui_kit/j.js" not in got and "ui_kit/k.js" in got
    vue = "<template><p>can't</p><!-- ui_kit/t --></template><style>/* ui_kit/v */</style>"
    assert "ui_kit" not in consumers.strip_comments(vue, ".vue")


def test_markup_script_ends_at_first_closing_tag_like_browsers():
    escaped = r'<script>var s = "<\/script>"; /* ui_kit/a */ f("ui_kit/b")</script>'
    got = consumers.strip_comments(escaped, ".html")
    assert "ui_kit/a" not in got and "ui_kit/b" in got
    # An unescaped closer ends the block, so what follows is page text and is kept as is.
    raw = '<script>var s = "</script>"; /* ui_kit/c */</script>'
    assert "ui_kit/c" in consumers.strip_comments(raw, ".html")


def test_copy_status():
    assert consumers.copy_status("0.4.0", "0.4.0") == "current"
    assert consumers.copy_status("0.3", "0.4.0") == "behind"
    assert consumers.copy_status("0.5", "0.4.0") == "ahead"
    assert consumers.copy_status("", "0.4.0") == "unknown"


def test_usage_lists_are_capped_but_total_is_kept(helpers, tmp_path):
    files = {f"m{i:02}.py": "import ui_kit\n" for i in range(consumers.MAX_LISTED + 5)}
    root = make_project(helpers, tmp_path / "many", "many", files)
    got = consumers.usages(root, consumers.project_files(root), {"ui-kit": ["ui_kit"]}, {})
    assert got["ui-kit"]["files"] == consumers.MAX_LISTED + 5
    assert len(got["ui-kit"]["top"]) == consumers.MAX_LISTED


# ------------------------------------------------------------------ drift, test command


def test_drift_labels():
    pin = [{"spec": "git tag hub-ui-v0.3.0", "version": "0.3.0"}]
    inst = {"version": "0.3.0", "editable": False, "commit": ""}
    label, status = consumers.drift_label(pin, inst, "0.4.0")
    assert status == "behind"
    assert label == "pinned git tag hub-ui-v0.3.0, installed 0.3.0, latest 0.4.0 -> behind"
    assert consumers.drift_label([], {**inst, "version": "0.4.0"}, "0.4.0")[1] == "current"
    assert consumers.drift_label([], {**inst, "editable": True}, "0.4.0")[1] == "editable"
    assert consumers.drift_label(pin, None, "0.2")[1] == "ahead"
    assert consumers.drift_label(pin, inst, "")[1] == "latest unknown"
    assert consumers.drift_label([{"spec": ">=1", "version": ""}], None, "2.0")[1] == "unknown"


def test_test_command_declared_or_guessed(helpers, tmp_path):
    declared = make_project(helpers, tmp_path / "a", "a", config='test = "make check"\n')
    assert consumers.test_command(declared) == ("make check", False)
    pytest_proj = make_project(helpers, tmp_path / "b", "b", {"pytest.ini": "[pytest]\n"})
    assert consumers.test_command(pytest_proj) == ("pytest", True)
    django = make_project(helpers, tmp_path / "c", "c", {"manage.py": ""})
    assert consumers.test_command(django) == ("python manage.py test", True)
    assert consumers.test_command(make_project(helpers, tmp_path / "d", "d")) == ("", False)
    assert load(declared).test == "make check"


# ------------------------------------------------------------------ whole scan, CLI


def full_world(helpers, tmp_path):
    source_repo(helpers, tmp_path)
    app = consumer_app(helpers, tmp_path)
    add_dist(app, "ui-kit", "0.3.0", top="ui_kit")
    make_project(helpers, tmp_path / "plain", "plain", {"x.py": "print(1)\n"})
    return app


def test_cli_with_package_name(helpers, tmp_path, run_cli):
    full_world(helpers, tmp_path)
    code, out, _ = run_cli("consumers", "UI_kit")
    assert code == 0
    assert "ui-kit  latest 0.4.0  (source: kit-repo packages/ui-kit)" in out
    assert "shop-app" in out and "plain" not in out and "kit-repo\n" not in out
    assert "requirements.txt:2" in out
    assert "pinned >=0.3, installed 0.3.0, latest 0.4.0 -> behind" in out
    assert "usage:     3 file(s)" in out
    assert "pytest (guessed)" in out


def test_cli_json_and_unknown_latest(helpers, tmp_path, run_cli):
    full_world(helpers, tmp_path)
    code, out, _ = run_cli("consumers", "--json", "ui-kit", "django")
    data = json.loads(out)
    assert code == 0 and data["mode"] == "named"
    django, kit = data["packages"]
    assert kit["latest"] == "0.4.0" and kit["consumers"][0]["status"] == "behind"
    assert kit["consumers"][0]["usage"]["files"] == 3
    assert django["latest"] == "" and django["consumers"][0]["status"] == "latest unknown"


def test_cli_without_names_lists_shared_packages(helpers, tmp_path, run_cli):
    full_world(helpers, tmp_path)
    code, out, _ = run_cli("--root", tmp_path / "plain", "consumers")
    assert code == 0
    assert out.strip() == "ui-kit  latest 0.4.0  1 consumer(s): shop-app"


def test_cli_without_names_in_source_project_reports_its_packages(helpers, tmp_path, run_cli):
    full_world(helpers, tmp_path)
    code, out, _ = run_cli("--root", tmp_path / "kit-repo", "consumers")
    assert code == 0 and out.startswith("ui-kit  latest 0.4.0")
    assert "shop-app" in out and "    drift:" in out


def test_nothing_found_exits_zero(tmp_path, run_cli):
    code, out, _ = run_cli("--root", tmp_path, "consumers")
    assert code == 0 and "No shared package" in out
    code, out, _ = run_cli("--root", tmp_path, "consumers", "--json")
    assert code == 0 and json.loads(out)["packages"] == []


def test_manual_entries_and_broken_file(helpers, tmp_path, run_cli, pbrain_home):
    full_world(helpers, tmp_path)
    (pbrain_home / "consumers.toml").write_text(
        '[[consumer]]\npackage = "ui_kit"\nname = "billing-portal"\n'
        'where = "other machine / over HTTP"\ntest = "manual smoke test of the login page"\n',
        encoding="utf-8",
    )
    _, out, _ = run_cli("consumers", "ui-kit")
    assert "billing-portal  [manual] other machine / over HTTP" in out
    assert "manual smoke test of the login page" in out
    _, out, _ = run_cli("--root", tmp_path / "plain", "consumers")
    assert "2 consumer(s): shop-app, billing-portal" in out
    (pbrain_home / "consumers.toml").write_text("[[consumer\nbroken", encoding="utf-8")
    code, out, err = run_cli("consumers", "ui-kit")
    assert code == 0 and "shop-app" in out and "consumers.toml: ignored" in err


# ------------------------------------------------------------------ check warning


def test_check_warns_only_when_a_package_dir_changed(helpers, tmp_path):
    kit = source_repo(helpers, tmp_path)
    app = consumer_app(helpers, tmp_path)
    add_dist(app, "ui-kit", "0.3.0", top="ui_kit")
    config = load(kit)
    assert consumers.check_warnings(config, ["README.txt", "docs/x.md"]) == []
    assert consumers.check_warnings(config, ["packages/ui-kit/README.md"]) == []
    _, warnings = check.run(config, ["packages/ui-kit/ui_kit/core.py"])
    line = next(w for w in warnings if w.startswith("consumers:"))
    assert line == (
        "consumers: ui-kit changed; used by 1 project(s): shop-app (pinned >=0.3, "
        "installed 0.3.0); run `pbrain consumers ui-kit`"
    )
    assert "\n" not in line


def test_check_ignores_consumers_when_registry_is_empty(helpers, tmp_path, pbrain_home):
    kit = source_repo(helpers, tmp_path)
    (pbrain_home / "projects.json").unlink()
    assert consumers.check_warnings(load(kit), ["packages/ui-kit/ui_kit/core.py"]) == []
    errors, warnings = check.run(load(kit), ["packages/ui-kit/ui_kit/core.py"])
    assert not [w for w in warnings if w.startswith("consumers:")]


def test_check_warning_names_are_capped(helpers, tmp_path):
    kit = source_repo(helpers, tmp_path)
    for i in range(consumers.MAX_NAMES + 2):
        consumer_app(helpers, tmp_path, name=f"app{i}")
    (line,) = consumers.check_warnings(load(kit), ["packages/ui-kit/ui_kit/core.py"])
    assert f"used by {consumers.MAX_NAMES + 2} project(s)" in line and "+2 more" in line


def test_source_names_skip_tests_and_docs_packages():
    files = [
        "packages/ui-kit/ui_kit/__init__.py",
        "packages/ui-kit/tests/__init__.py",
        "packages/ui-kit/docs/__init__.py",
        "packages/ui-kit/ui_kit/sub/__init__.py",
    ]
    assert consumers._source_names(Path("."), "packages/ui-kit", files) == ["ui_kit"]


def test_check_attributes_a_file_to_the_innermost_package(helpers, tmp_path):
    kit = make_project(
        helpers,
        tmp_path / "tool-repo",
        "tool-repo",
        {
            "pyproject.toml": '[project]\nname = "big-tool"\nversion = "1.0.0"\n',
            "src/big_tool/__init__.py": "",
            "packages/ui-kit/pyproject.toml": '[project]\nname = "ui-kit"\nversion = "0.4.0"\n',
            "packages/ui-kit/ui_kit/__init__.py": "",
        },
    )
    app = consumer_app(helpers, tmp_path)
    add_dist(app, "big-tool", "1.0.0", top="big_tool")
    add_dist(app, "ui-kit", "0.3.0", top="ui_kit")
    config = load(kit)
    warnings = consumers.check_warnings(config, ["packages/ui-kit/ui_kit/__init__.py"])
    assert [w.split(";")[0] for w in warnings] == ["consumers: ui-kit changed"]
    warnings = consumers.check_warnings(config, ["src/big_tool/__init__.py"])
    assert [w.split(";")[0] for w in warnings] == ["consumers: big-tool changed"]
