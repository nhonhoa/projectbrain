import json
import tomllib
from dataclasses import replace
from pathlib import Path

import pytest

from pbrain import wiki, wikisync
from pbrain.config import CasesConfig, Config, WikiConfig, load

_write_text = Path.write_text


@pytest.fixture(autouse=True)
def lf_files(monkeypatch):
    """Write text files with LF on every platform so byte comparisons are exact."""

    def write_text(self, data, encoding=None, errors=None, newline=None):
        return _write_text(self, data, encoding, errors, newline or "\n")

    monkeypatch.setattr(Path, "write_text", write_text)


SECTIONS = ("## Intent", "## Reality", "## Gaps", "## Related")
VI_SECTIONS = ("## Ý định", "## Thực tế", "## Chỗ lệch", "## Liên quan")


def cfg(tmp_path, topics=(("billing", "Billing", ""),), **kw):
    (tmp_path / "wiki").mkdir(exist_ok=True)
    return Config(root=tmp_path, wiki=WikiConfig(dir="wiki", topics=topics, **kw))


def body(related="x", sections=SECTIONS):
    parts = [f"{s}\ntext" for s in sections[:-1]] + [f"{sections[-1]}\n{related}"]
    return "\n".join(parts) + "\n"


def put(
    tmp_path, name, title=None, *, type="rule", status="active", topic="billing",
    summary="Sum.", extra="", text=None, newline="\n", sections=SECTIONS, related="x",
):  # fmt: skip
    head = [f"title: {title or name[:-3]}", f"type: {type}", f"status: {status}", "trust: agreed"]
    if topic is not None:
        head.append(f"topic: {topic}")
    if summary is not None:
        head.append(f"summary: {summary}")
    head.append("verified: 2026-01-01")
    fm = "---\n" + "\n".join(head) + "\n" + (extra + "\n" if extra else "") + "---\n"
    content = fm + (text if text is not None else body(related, sections))
    path = tmp_path / "wiki" / name
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(content.replace("\n", newline).encode("utf-8"))
    return path


def read(tmp_path, name):
    return (tmp_path / "wiki" / name).read_bytes().decode("utf-8")


def snapshot(tmp_path):
    return {p.name: p.read_bytes() for p in (tmp_path / "wiki").glob("*.md")}


def managed_index(tmp_path):
    (tmp_path / "wiki").mkdir(exist_ok=True)
    (tmp_path / "wiki" / "index.md").write_text("# i\n<!-- pbrain:index -->\n", encoding="utf-8")


# ---------------------------------------------------------------- managed / legacy


def test_legacy_wiki_is_untouched(tmp_path):
    c = cfg(tmp_path, topics=())
    put(tmp_path, "a.md")
    (tmp_path / "wiki" / "index.md").write_text("- [A](a.md) - hand\n", encoding="utf-8")
    before = snapshot(tmp_path)
    result = wikisync.sync(c)
    assert result.legacy and result.changed == []
    assert snapshot(tmp_path) == before
    assert not wikisync.is_managed(c)


def test_empty_wiki_gets_generated_index(tmp_path):
    c = cfg(tmp_path, topics=())
    result = wikisync.sync(c)
    assert not result.legacy and result.changed == ["index.md"]
    text = read(tmp_path, "index.md")
    assert wikisync.INDEX_MARK in text and text.startswith("# Wiki index")
    assert wikisync.is_managed(c)
    assert wikisync.sync(c).changed == []


def test_missing_wiki_dir_is_noop(tmp_path):
    c = Config(root=tmp_path, wiki=WikiConfig(dir="nowhere"))
    assert wikisync.sync(c).changed == []


def test_empty_index_file_with_no_pages_is_managed_by_sync(tmp_path):
    c = cfg(tmp_path)
    (tmp_path / "wiki" / "index.md").write_text("", encoding="utf-8")
    assert wikisync.sync(c).changed == ["index.md"]


def test_page_without_front_matter_is_skipped(tmp_path):
    c = cfg(tmp_path)
    managed_index(tmp_path)
    (tmp_path / "wiki" / "raw.md").write_text("just text\n", encoding="utf-8")
    put(tmp_path, "a.md")
    wikisync.sync(c)
    assert read(tmp_path, "raw.md") == "just text\n"
    assert "raw.md" not in read(tmp_path, "index.md")


def test_non_utf8_page_is_skipped(tmp_path):
    c = cfg(tmp_path)
    managed_index(tmp_path)
    (tmp_path / "wiki" / "bad.md").write_bytes(b"---\ntitle: \xff\xfe\n---\n")
    put(tmp_path, "a.md")
    wikisync.sync(c)
    assert (tmp_path / "wiki" / "bad.md").read_bytes() == b"---\ntitle: \xff\xfe\n---\n"
    assert "a.md" in read(tmp_path, "index.md")


# ---------------------------------------------------------------- index rendering


def test_index_structure_and_order(tmp_path):
    c = cfg(tmp_path, topics=(("billing", "Billing", "Money"), ("ops", "Operations", "")))
    managed_index(tmp_path)
    put(tmp_path, "g.md", "Zed gotcha", type="gotcha", extra="tags: [a, b]")
    put(tmp_path, "r2.md", "Beta rule", type="rule")
    put(tmp_path, "r1.md", "Alpha rule", type="rule", summary="Does a")
    put(tmp_path, "c.md", "Concept one", type="concept")
    put(tmp_path, "o.md", "Ops thing", topic="ops", type="decision")
    wikisync.sync(c)
    lines = read(tmp_path, "index.md").splitlines()
    assert lines[0] == "# Wiki index"
    assert lines[2].startswith("<!-- pbrain:index")
    assert "## Topics" in lines
    assert "- **Billing** (4) - Money" in lines
    assert "- **Operations** (1)" in lines
    text = "\n".join(lines)
    assert text.index("### Concepts") < text.index("### Rules") < text.index("### Gotchas")
    assert text.index("Alpha rule") < text.index("Beta rule")
    assert "- [Alpha rule](r1.md) - Does a" in lines
    assert "- [Zed gotcha](g.md) - Sum. `a` `b`" in lines
    assert text.index("## Billing") < text.index("## Operations")
    assert "### Decisions" in text


def test_index_empty_topic_not_listed_as_section_but_in_topics(tmp_path):
    c = cfg(tmp_path, topics=(("billing", "Billing", ""), ("ops", "Ops", "")))
    managed_index(tmp_path)
    put(tmp_path, "a.md")
    wikisync.sync(c)
    text = read(tmp_path, "index.md")
    assert "- **Ops** (0)" in text and "## Ops" not in text.replace("- **Ops**", "")


def test_inferred_trust_marker(tmp_path):
    c = cfg(tmp_path)
    managed_index(tmp_path)
    put(tmp_path, "a.md", "A").write_text(
        read(tmp_path, "a.md").replace("trust: agreed", "trust: inferred"), encoding="utf-8"
    )
    wikisync.sync(c)
    assert "- [A](a.md) - Sum. *(inferred)*" in read(tmp_path, "index.md")


def test_retired_pages_in_last_section(tmp_path):
    c = cfg(tmp_path)
    managed_index(tmp_path)
    put(tmp_path, "new.md", "New")
    put(tmp_path, "old.md", "Old", status="superseded", extra="superseded_by: new.md")
    put(tmp_path, "dep.md", "Dep", status="deprecated")
    wikisync.sync(c)
    text = read(tmp_path, "index.md")
    head, _, tail = text.partition("## Superseded and deprecated")
    assert "Old" not in head and "Dep" not in head
    assert "- [Old](old.md) - Sum. -> [New](new.md)" in tail
    assert "- [Dep](dep.md) - Sum. (deprecated)" in tail


def test_superseded_by_without_extension(tmp_path):
    c = cfg(tmp_path)
    managed_index(tmp_path)
    put(tmp_path, "new.md", "New")
    put(tmp_path, "old.md", "Old", status="superseded", extra="superseded_by: new")
    wikisync.sync(c)
    assert "-> [New](new.md)" in read(tmp_path, "index.md")
    assert "- replaces: [Old](old.md)" in read(tmp_path, "new.md")


def test_superseded_by_empty_is_safe(tmp_path):
    c = cfg(tmp_path)
    managed_index(tmp_path)
    put(tmp_path, "old.md", "Old", status="superseded", extra="superseded_by:")
    wikisync.sync(c)
    assert "- [Old](old.md) - Sum. (superseded)" in read(tmp_path, "index.md")


def test_page_without_topic_goes_under_no_topic(tmp_path):
    c = cfg(tmp_path)
    managed_index(tmp_path)
    put(tmp_path, "a.md", topic=None)
    put(tmp_path, "b.md", topic="undeclared")
    wikisync.sync(c)
    text = read(tmp_path, "index.md")
    assert "## No topic" in text and "- [a](a.md)" in text
    assert "## undeclared" in text


def test_vietnamese_labels_from_sections_and_lang(tmp_path):
    managed_index(tmp_path)
    c = cfg(tmp_path, sections=VI_SECTIONS)
    put(tmp_path, "a.md", sections=VI_SECTIONS)
    wikisync.sync(c)
    text = read(tmp_path, "index.md")
    assert "# Mục lục wiki" in text and "## Chủ đề" in text and "### Quy tắc" in text
    c2 = cfg(tmp_path, lang="vi")
    assert wikisync.labels(c2)["topics"] == "Chủ đề"
    assert wikisync.labels(cfg(tmp_path, lang="xx"))["topics"] == "Topics"


def test_title_with_brackets_and_summary_with_colon(tmp_path):
    c = cfg(tmp_path)
    managed_index(tmp_path)
    put(tmp_path, "a.md", "Use [x] here", summary="Rule: do it")
    wikisync.sync(c)
    assert "- [Use (x) here](a.md) - Rule: do it" in read(tmp_path, "index.md")
    assert wiki.parse_front_matter(read(tmp_path, "a.md"))["summary"] == "Rule: do it"


def test_tags_forms(tmp_path):
    for extra in ("tags: [a, b]", "tags: a, b", "tags:\n  - a\n  - b"):
        put(tmp_path, "a.md", extra=extra)
        page = wikisync.load_pages(cfg(tmp_path))["a.md"]
        assert page.tags == ["a", "b"]


def test_quotes_kept_when_not_a_pair():
    meta = wiki.parse_front_matter('---\ntitle: Quy tắc "các kho khác"\nx: "q"\n---\n')
    assert meta["title"] == 'Quy tắc "các kho khác"' and meta["x"] == "q"
    assert wikisync.one_line("'quoted'") == "quoted"
    assert wikisync.one_line('say "hi"') == 'say "hi"'


def test_one_line_strips_comment_marker_and_truncates():
    assert wikisync.one_line("a #b  c") == "a b c"
    assert len(wikisync.one_line("x" * 500)) == wikisync.MAX_SUMMARY


# ---------------------------------------------------------------- reference blocks


def test_backlink_block_and_relation(tmp_path):
    c = cfg(tmp_path)
    managed_index(tmp_path)
    put(tmp_path, "a.md", "A", related="- depends on: [B](b.md)")
    put(tmp_path, "b.md", "B")
    result = wikisync.sync(c)
    assert "b.md" in result.changed and "a.md" not in result.changed
    b = read(tmp_path, "b.md")
    assert b.endswith(
        "## Related\nx\n\n<!-- pbrain:refs -->\n"
        "- referenced by: [A](a.md) (depends on)\n<!-- /pbrain:refs -->\n"
    )


def test_second_sync_is_noop_chain_and_cycle(tmp_path):
    c = cfg(tmp_path)
    managed_index(tmp_path)
    put(tmp_path, "a.md", "A", related="- uses: [B](b.md)")
    put(tmp_path, "b.md", "B")
    wikisync.sync(c)
    snap = snapshot(tmp_path)
    assert wikisync.sync(c).changed == []
    assert snapshot(tmp_path) == snap
    # A <-> B: B links back to A itself, so A gets no block for B and nothing loops.
    put(tmp_path, "b.md", "B", related="- see: [A](a.md)")
    wikisync.sync(c)
    snap = snapshot(tmp_path)
    assert wikisync.sync(c).changed == []
    assert snapshot(tmp_path) == snap
    assert "pbrain:refs" not in read(tmp_path, "a.md")
    assert "pbrain:refs" not in read(tmp_path, "b.md")


def test_generated_links_are_not_real_links(tmp_path):
    c = cfg(tmp_path)
    managed_index(tmp_path)
    put(tmp_path, "a.md", "A", related="- uses: [B](b.md)")
    put(tmp_path, "b.md", "B")
    wikisync.sync(c)
    pages = wikisync.load_pages(c)
    assert pages["b.md"].links == {}


def test_block_removed_restores_original_bytes(tmp_path):
    c = cfg(tmp_path)
    managed_index(tmp_path)
    put(tmp_path, "b.md", "B")
    original = read(tmp_path, "b.md")
    a = put(tmp_path, "a.md", "A", related="- uses: [B](b.md)")
    wikisync.sync(c)
    assert read(tmp_path, "b.md") != original
    a.unlink()
    wikisync.sync(c)
    assert read(tmp_path, "b.md") == original
    # removing only the link
    a = put(tmp_path, "a.md", "A", related="- uses: [B](b.md)")
    wikisync.sync(c)
    put(tmp_path, "a.md", "A")
    wikisync.sync(c)
    assert read(tmp_path, "b.md") == original


def test_text_outside_markers_unchanged_and_block_is_replaced(tmp_path):
    c = cfg(tmp_path)
    managed_index(tmp_path)
    put(tmp_path, "b.md", "B", related="hand written")
    put(tmp_path, "a.md", "A", related="- uses: [B](b.md)")
    wikisync.sync(c)
    b = read(tmp_path, "b.md")
    stale = b.replace("[A](a.md)", "[WRONG](zzz.md)")
    (tmp_path / "wiki" / "b.md").write_text(stale, encoding="utf-8", newline="\n")
    wikisync.sync(c)
    assert read(tmp_path, "b.md") == b


def test_block_before_following_heading_and_missing_section(tmp_path):
    c = cfg(tmp_path)
    managed_index(tmp_path)
    put(tmp_path, "a.md", "A", related="- uses: [B](b.md)", text="x\n")
    text = "## Intent\ni\n## Related\nr\n## Appendix\nz\n"
    put(tmp_path, "b.md", "B", text=text)
    put(tmp_path, "d.md", "D", text="## Intent\ni\n")
    put(tmp_path, "e.md", "E", text="## Related   \nr\n## Appendix\nz\n")
    put(tmp_path, "f.md", "F", text="## Intent\n[B](b.md)\n## Related\nr\n- uses: [D](d.md)\n")
    put(tmp_path, "g.md", "G", text="## Related\n- uses: [E](e.md)\n[D](d.md)\n")
    wikisync.sync(c)
    b = read(tmp_path, "b.md")
    assert "r\n\n<!-- pbrain:refs -->" in b and b.index("/pbrain:refs") < b.index("## Appendix")
    assert "<!-- /pbrain:refs -->\n\n## Appendix\nz\n" in b
    d = read(tmp_path, "d.md")
    assert "## Intent\ni\n\n<!-- pbrain:refs -->\n" in d and d.endswith("<!-- /pbrain:refs -->\n")
    e = read(tmp_path, "e.md")
    assert e.index("pbrain:refs") < e.index("## Appendix")
    assert wikisync.sync(c).changed == []


def test_block_uses_last_configured_section_vietnamese(tmp_path):
    c = cfg(tmp_path, sections=VI_SECTIONS)
    managed_index(tmp_path)
    put(tmp_path, "a.md", "A", related="- dùng: [B](b.md)", sections=VI_SECTIONS)
    put(tmp_path, "b.md", "B", sections=VI_SECTIONS)
    wikisync.sync(c)
    assert "- được trỏ tới bởi: [A](a.md) (dùng)" in read(tmp_path, "b.md")


def test_crlf_page_stays_crlf(tmp_path):
    c = cfg(tmp_path)
    managed_index(tmp_path)
    put(tmp_path, "a.md", "A", related="- uses: [B](b.md)")
    put(tmp_path, "b.md", "B", newline="\r\n")
    wikisync.sync(c)
    b = read(tmp_path, "b.md")
    assert "\r\n" in b and b.replace("\r\n", "").count("\n") == 0
    assert wikisync.sync(c).changed == []


def test_link_forms_anchor_and_dot_slash(tmp_path):
    c = cfg(tmp_path)
    managed_index(tmp_path)
    put(tmp_path, "a.md", "A", related="- uses: [B](./b.md#top)")
    put(tmp_path, "b.md", "B")
    put(tmp_path, "c.md", "C", related="- uses: [B](b.md#x)")
    wikisync.sync(c)
    b = read(tmp_path, "b.md")
    assert "referenced by: [A](a.md) (uses)" in b and "[C](c.md) (uses)" in b
    # a link the page already has to the source is not repeated
    put(tmp_path, "b.md", "B", related="[A](a.md)")
    wikisync.sync(c)
    assert "[A](a.md)" in read(tmp_path, "b.md")
    assert "referenced by: [A]" not in read(tmp_path, "b.md")


def test_replaces_line(tmp_path):
    c = cfg(tmp_path)
    managed_index(tmp_path)
    put(tmp_path, "new.md", "New")
    put(tmp_path, "old.md", "Old", status="superseded", extra="superseded_by: new.md")
    wikisync.sync(c)
    assert "- replaces: [Old](old.md)" in read(tmp_path, "new.md")
    # an already-linked predecessor is not listed
    put(tmp_path, "new.md", "New", related="[Old](old.md)")
    wikisync.sync(c)
    assert "replaces:" not in read(tmp_path, "new.md")


def covers(*items):
    return "covers:\n" + "\n".join(f"  - {i}" for i in items)


def test_same_code_exact_symbol_whole_file_and_same_file(tmp_path):
    (tmp_path / "src").mkdir()
    for n in ("x", "y"):
        (tmp_path / "src" / f"{n}.py").write_text("def f():\n    pass\ndef g():\n    pass\n")
    c = cfg(tmp_path)
    managed_index(tmp_path)
    put(tmp_path, "a.md", "A", extra=covers("src/x.py::f"))
    put(tmp_path, "b.md", "B", extra=covers("src/x.py::f"))
    put(tmp_path, "w.md", "W", extra=covers("src/x.py"))
    put(tmp_path, "g.md", "G", extra=covers("src/x.py::g"))
    put(tmp_path, "o.md", "O", extra=covers("src/y.py::f"))
    put(tmp_path, "i.md", "I", status="deprecated", extra=covers("src/x.py::f"))
    wikisync.sync(c)
    a = read(tmp_path, "a.md")
    assert "- same code: [B](b.md) (`src/x.py::f`)" in a
    assert "- same code: [W](w.md) (`src/x.py`)" in a
    assert "[G](g.md)" not in a and "[O]" not in a and "[I]" not in a
    assert "pbrain:refs" not in read(tmp_path, "o.md")
    assert "pbrain:refs" not in read(tmp_path, "i.md")
    assert "[A](a.md)" in read(tmp_path, "w.md") and "[G](g.md)" in read(tmp_path, "w.md")
    graph = wikisync.build(c)
    assert [n for n, _ in graph.same_file["a.md"]] == ["g.md"]
    assert [n for n, _ in graph.same_file["g.md"]] == ["a.md", "b.md"]


def test_same_code_cap_adds_more_line(tmp_path):
    c = cfg(tmp_path)
    managed_index(tmp_path)
    total = wikisync.MAX_SAME_CODE + 4  # each page has MAX + 3 neighbours
    for n in range(total):
        put(tmp_path, f"p{n:02d}.md", f"P{n:02d}", extra=covers("src/x.py::f"))
    wikisync.sync(c)
    text = read(tmp_path, "p00.md")
    assert text.count("- same code: [") == wikisync.MAX_SAME_CODE
    assert "- same code: 3 more: `pbrain wiki related p00.md`" in text
    assert wikisync.sync(c).changed == []


def test_cases_listed_missing_or_invalid_dir(tmp_path):
    c = replace(cfg(tmp_path), cases=CasesConfig(dir="wiki/cases"))
    managed_index(tmp_path)
    put(tmp_path, "a.md", "A")
    wikisync.sync(c)  # no cases dir
    cases = tmp_path / "wiki" / "cases"
    cases.mkdir()
    (cases / "bad.json").write_text("{nope", encoding="utf-8")
    (cases / "list.json").write_text("[]", encoding="utf-8")
    (cases / "x.json").write_text(
        json.dumps({"cases": [{"decision": "../a.md"}, {"decision": 3}, "str"]}), encoding="utf-8"
    )
    (cases / "y.json").write_text(
        json.dumps({"cases": [{"decision": "../ghost.md"}]}), encoding="utf-8"
    )
    wikisync.sync(c)
    a = read(tmp_path, "a.md")
    assert "- cases: [x.json](cases/x.json)" in a and "y.json" not in a and "bad.json" not in a
    assert wikisync.sync(c).changed == []


# ---------------------------------------------------------------- check / CLI


def test_write_false_lists_stale_and_writes_nothing(tmp_path):
    c = cfg(tmp_path)
    managed_index(tmp_path)
    put(tmp_path, "a.md", "A", related="- uses: [B](b.md)")
    put(tmp_path, "b.md", "B")
    before = snapshot(tmp_path)
    result = wikisync.sync(c, write=False)
    assert sorted(result.changed) == ["b.md", "index.md"]
    assert snapshot(tmp_path) == before


def test_cli_sync_check_and_write(tmp_path, run_cli):
    (tmp_path / "pbrain.toml").write_text(
        'project = "p"\n[wiki]\ndir = "wiki"\n[wiki.topics]\nbilling = "Billing"\n',
        encoding="utf-8",
    )
    managed_index(tmp_path)
    put(tmp_path, "a.md")
    code, out, _ = run_cli("--root", tmp_path, "wiki", "sync", "--check")
    assert code == 1 and "out of date  index.md" in out
    code, out, _ = run_cli("--root", tmp_path, "wiki", "sync")
    assert code == 0 and "updated  index.md" in out
    code, out, _ = run_cli("--root", tmp_path, "wiki", "sync", "--check")
    assert code == 0
    code, out, _ = run_cli("--root", tmp_path, "wiki", "sync", "--check", "--migrate")
    assert code == 2


def test_cli_sync_legacy_message(tmp_path, run_cli):
    (tmp_path / "pbrain.toml").write_text('[wiki]\ndir = "wiki"\n', encoding="utf-8")
    put(tmp_path, "a.md")
    (tmp_path / "wiki" / "index.md").write_text("- [A](a.md)\n", encoding="utf-8")
    code, out, _ = run_cli("--root", tmp_path, "wiki", "sync")
    assert code == 0 and "Nothing done" in out


# ---------------------------------------------------------------- migrate


OLD_INDEX = """# Index

## Billing: rules
- [Rounding](rounding.md) - Round half up
- [Terms](terms.md) — Net 30 days

## Gotcha
- [Trap](trap.md): Watch the clock

## Hạ tầng
- [Deploy](deploy.md)
"""


def legacy_wiki(tmp_path, newline="\n"):
    put(tmp_path, "rounding.md", "Rounding", topic=None, summary=None, newline=newline)
    put(tmp_path, "terms.md", "Terms", topic=None, summary=None)
    put(tmp_path, "trap.md", "Trap", type="gotcha", topic=None, summary=None)
    put(tmp_path, "deploy.md", "Deploy", topic=None, summary=None)
    put(tmp_path, "free.md", "Free", topic=None, summary=None, text="# H\n\n- Plain *line* here\n")
    (tmp_path / "wiki" / "index.md").write_text(OLD_INDEX, encoding="utf-8", newline="\n")


def test_migrate_converts_headings_and_summaries(tmp_path):
    (tmp_path / "pbrain.toml").write_text('project = "p"\n[wiki]\ndir = "wiki"\n', "utf-8")
    legacy_wiki(tmp_path)
    c = load(tmp_path)
    result = wikisync.sync(c, migrate=True)
    assert not result.legacy and "pbrain.toml" in result.changed
    meta = {n: wiki.parse_front_matter(read(tmp_path, n)) for n in snapshot(tmp_path)}
    assert meta["rounding.md"]["topic"] == "billing"
    assert meta["rounding.md"]["summary"] == "Round half up"
    assert meta["terms.md"]["summary"] == "Net 30 days"
    assert meta["trap.md"]["topic"] == "general" and meta["trap.md"]["summary"] == "Watch the clock"
    assert meta["deploy.md"]["topic"] == "ha-tang" and meta["deploy.md"]["summary"] == "text"
    assert meta["free.md"]["topic"] == "general" and meta["free.md"]["summary"] == "Plain line here"
    toml = tomllib.loads((tmp_path / "pbrain.toml").read_text(encoding="utf-8"))
    topics = toml["wiki"]["topics"]
    assert list(topics) == ["billing", "general", "ha-tang"]  # old index order, general
    assert topics["ha-tang"] == "Hạ tầng"
    assert [t[0] for t in load(tmp_path).wiki.topics] == ["billing", "general", "ha-tang"]
    assert wikisync.is_managed(c)
    # topic and summary come right after `type:`
    lines = read(tmp_path, "rounding.md").splitlines()
    assert lines[lines.index("type: rule") + 1].startswith(("topic:", "summary:"))


def test_migrate_is_idempotent(tmp_path):
    (tmp_path / "pbrain.toml").write_text('[wiki]\ndir = "wiki"\n', "utf-8")
    legacy_wiki(tmp_path)
    wikisync.sync(load(tmp_path), migrate=True)
    snap = snapshot(tmp_path)
    toml = (tmp_path / "pbrain.toml").read_bytes()
    result = wikisync.sync(load(tmp_path), migrate=True)
    assert result.changed == []
    assert snapshot(tmp_path) == snap and (tmp_path / "pbrain.toml").read_bytes() == toml


def test_migrate_order_follows_index_not_file_names(tmp_path):
    (tmp_path / "pbrain.toml").write_text('[wiki]\ndir = "wiki"\n', "utf-8")
    put(tmp_path, "a.md", "A", topic=None, summary=None)
    put(tmp_path, "z.md", "Z", topic=None, summary=None)
    (tmp_path / "wiki" / "index.md").write_text(
        "## Zeta\n- [Z](z.md) - z\n## Alpha\n- [A](a.md) - a\n", encoding="utf-8"
    )
    wikisync.sync(load(tmp_path), migrate=True)
    assert [t[0] for t in load(tmp_path).wiki.topics] == ["zeta", "alpha"]


def test_migrate_keeps_existing_values_and_crlf(tmp_path):
    (tmp_path / "pbrain.toml").write_text(
        '[wiki]\ndir = "wiki"\n\n[wiki.topics]\nbilling = "Billing"\n\n[other]\nx = 1\n', "utf-8"
    )
    legacy_wiki(tmp_path, newline="\r\n")
    put(tmp_path, "keep.md", "Keep", topic="billing", summary="Mine")
    (tmp_path / "wiki" / "index.md").write_text(
        OLD_INDEX + "- [Keep](keep.md) - Old text\n", encoding="utf-8"
    )
    wikisync.sync(load(tmp_path), migrate=True)
    meta = wiki.parse_front_matter(read(tmp_path, "keep.md"))
    assert meta["topic"] == "billing" and meta["summary"] == "Mine"
    rounding = read(tmp_path, "rounding.md")
    assert "\r\n" in rounding and rounding.replace("\r\n", "").count("\n") == 0
    toml_text = (tmp_path / "pbrain.toml").read_text(encoding="utf-8")
    toml = tomllib.loads(toml_text)
    assert toml["wiki"]["topics"]["billing"] == "Billing" and "general" in toml["wiki"]["topics"]
    assert toml["other"] == {"x": 1} and toml_text.count("[wiki.topics]") == 1


def test_declare_topics_creates_file_and_summary_roundtrip(tmp_path):
    assert wikisync.declare_topics(tmp_path, [("hạ-tầng", "Hạ tầng", 'Máy "chủ"'), ("a", "A", "")])
    data = tomllib.loads((tmp_path / "pbrain.toml").read_text(encoding="utf-8"))
    assert data["wiki"]["topics"]["hạ-tầng"] == {"title": "Hạ tầng", "summary": 'Máy "chủ"'}
    assert not wikisync.declare_topics(tmp_path, [("a", "A", "")])
    assert [t[0] for t in load(tmp_path).wiki.topics] == ["hạ-tầng", "a"]


def test_migrate_without_toml_creates_it(tmp_path):
    c = cfg(tmp_path, topics=())
    legacy_wiki(tmp_path)
    wikisync.sync(c, migrate=True)
    assert tomllib.loads((tmp_path / "pbrain.toml").read_text(encoding="utf-8"))["wiki"]["topics"]


def test_migrate_with_write_false_is_legacy(tmp_path):
    c = cfg(tmp_path, topics=())
    legacy_wiki(tmp_path)
    before = snapshot(tmp_path)
    assert wikisync.sync(c, write=False, migrate=True).legacy
    assert snapshot(tmp_path) == before


def test_handwritten_index_parsing():
    entries = wikisync.read_handwritten_index(OLD_INDEX)
    assert list(entries) == ["rounding.md", "terms.md", "trap.md", "deploy.md"]
    assert entries["rounding.md"] == ("Billing: rules", "Round half up")
    assert entries["trap.md"] == ("Gotcha", "Watch the clock")
    assert wikisync._topic_of_heading("Quy tắc") == ""
    assert wikisync._topic_of_heading("Billing: Quy tắc") == "Billing"
    assert wikisync.slugify("Quy tắc đẹp!") == "quy-tac-dep"


def test_set_fields_leaves_other_lines():
    text = "---\r\ntitle: A\r\ntype: rule\r\nstatus: active\r\n---\r\nbody\r\n"
    out = wikisync.set_fields(text, {"topic": "t", "summary": "s"})
    expected = "---\r\ntitle: A\r\ntype: rule\r\ntopic: t\r\nsummary: s\r\nstatus: active\r\n"
    assert out == expected + "---\r\nbody\r\n"
    assert wikisync.set_fields("no front", {"a": "b"}) == "no front"
    filled = wikisync.set_fields("---\ntype: x\ntopic:\n---\n", {"topic": "t"})
    assert filled == "---\ntype: x\ntopic: t\n---\n"


# ---------------------------------------------------------------- lookups


def test_find_ranking_accents_prefix_topic(tmp_path):
    c = cfg(tmp_path, topics=(("billing", "Billing", ""), ("ops", "Ops", "")))
    put(tmp_path, "t.md", "Quy tắc làm tròn", text="## Intent\nnothing\n")
    put(tmp_path, "b.md", "Other", text="## Intent\nlàm tròn số\n")
    put(tmp_path, "m.md", "Round things", topic="ops", text="## Intent\nlàm tròn tiền tệ\n")
    hits = [p.name for p, _ in wikisync.find(c, ["lam", "tron"])]
    assert hits[0] == "t.md" and set(hits) == {"t.md", "b.md", "m.md"}
    assert [p.name for p, _ in wikisync.find(c, ["tron", "tien"])][0] == "m.md"
    assert [p.name for p, _ in wikisync.find(c, ["tron"], topic="ops")] == ["m.md"]
    assert wikisync.find(c, ["zzzz"]) == []
    assert len(wikisync.find(c, [])) == 3


def test_find_cli(tmp_path, run_cli):
    (tmp_path / "pbrain.toml").write_text('[wiki]\ndir = "wiki"\n', "utf-8")
    put(tmp_path, "t.md", "Quy tắc làm tròn", topic="x")
    code, out, _ = run_cli("--root", tmp_path, "wiki", "find", "lam", "tron")
    assert code == 0 and "t.md" in out and "Quy tắc làm tròn" in out
    code, out, _ = run_cli("--root", tmp_path, "wiki", "find", "zzz")
    assert "No wiki page matches" in out
    code, out, _ = run_cli("--root", tmp_path, "wiki", "find", "tron", "--topic", "nope")
    assert "No wiki page matches" in out


def test_related_cli_and_suggestions(tmp_path, run_cli):
    (tmp_path / "pbrain.toml").write_text('[wiki]\ndir = "wiki"\n', "utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("def f():\n    pass\ndef g():\n    pass\n")
    put(
        tmp_path,
        "a.md",
        "Alpha page",
        related="- uses: [Beta](b.md)",
        extra=covers("src/app.py::f"),
    )
    put(tmp_path, "b.md", "Beta", extra=covers("src/app.py::f"))
    put(tmp_path, "c.md", "Gamma", extra=covers("src/app.py::g"), related="see alpha page later")
    code, out, _ = run_cli("--root", tmp_path, "wiki", "related", "a")
    assert code == 0
    assert "links to: b.md" in out and "same code: b.md" in out and "same file: c.md" in out
    code, out, _ = run_cli("--root", tmp_path, "wiki", "related", "b.md")
    assert "referenced by: a.md" in out
    code, out, _ = run_cli("--root", tmp_path, "wiki", "related", "src/app.py")
    assert code == 0 and "a.md" in out and "covers: src/app.py::f" in out
    code, out, _ = run_cli("--root", tmp_path, "wiki", "related", "nothing/here.py")
    assert code == 1
    graph = wikisync.build(load(tmp_path))
    assert wikisync.suggestions(graph, "c.md") == ["a.md"]
    assert wikisync.suggestions(graph, "a.md") == []
    assert wikisync.suggestions(graph, "ghost.md") == []


def test_front_matter_value_with_hash_survives(tmp_path):
    c = cfg(tmp_path)
    managed_index(tmp_path)
    put(tmp_path, "a.md", "A", summary="Use C# for it")
    wikisync.sync(c)
    assert wikisync.sync(c).changed == []
