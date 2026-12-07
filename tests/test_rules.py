import json

from pbrain import onboard, rules
from pbrain.config import load

BILLING = (
    "Refunds above the limit need approval from a manager, because the finance team audits "
    "every refund each quarter and wants a name on each one."
)
API = "The api folder uses snake_case json keys and never camelCase, so clients can rely on it."
SPEC = "The export feature writes one csv file per month with these columns and these limits."

RULE_FILE = f"""Never delete user data.

## Build
Run `pytest -q` before every commit.

```
# Not a heading
## Also not a heading
```

<!-- pbrain:start -->
## pbrain
Managed text.
<!-- pbrain:end -->

## Billing
{BILLING}

## API
{API}

## Export spec
{SPEC}
"""


def _project(project, helpers, text=RULE_FILE, budget=60, name="CLAUDE.md"):
    helpers.write(
        project,
        "pbrain.toml",
        f'project = "demo"\n[check]\nruff = false\n[rules]\nmax_tokens = {budget}\n',
    )
    helpers.write(project, name, text)
    helpers.write(project, "api/app.py", "x = 1\n")
    return load(project)


def _by_heading(entry):
    return {s["heading"]: s for s in entry["sections"]}


def _candidates(project, helpers, plan, actions, batch="b01"):
    """Write one candidate per section; ``actions`` maps heading -> field overrides."""
    out = []
    sources = [s for b in plan["batches"] if b["id"] == batch for s in b["sources"]]
    for source in sources:
        text = (project / source["path"]).read_text(encoding="utf-8").splitlines()
        for section in source["sections"]:
            body = [
                ln
                for ln in text[section["start"] - 1 : section["end"]]
                if ln.strip() and not ln.startswith(("#", "`")) and len(ln.split()) >= 3
            ]
            quote = " ".join(body[0].split()[:12])
            item = {
                "id": section["id"],
                "source": source["path"],
                "heading": section["heading"],
                "action": "keep",
                "quote": quote,
                "confidence": "high",
                "reason": "needed always",
            }
            item.update(actions.get(section["heading"], {}))
            out.append(json.dumps(item))
    helpers.write(project, f".pbrain/onboard/candidates/{batch}.jsonl", "\n".join(out) + "\n")


MOVE = {
    "Billing": {
        "action": "wiki",
        "when": "Before changing billing or refunds",
        "title": "Refund approval",
        "topic": "billing",
        "kind": "rule",
        "claim": "Refunds need a manager.",
        "target": "docs/wiki/refund-approval.md",
    },
    "API": {
        "action": "nested",
        "when": "When working in api/",
        "title": "api/CLAUDE.md",
        "target": "api/CLAUDE.md",
    },
    "Export spec": {
        "action": "spec",
        "when": "Before touching the export feature",
        "title": "Export spec",
        "target": "docs/specs/export.md",
    },
}


def test_sections_preamble_fences_and_managed_block(project, helpers):
    config = _project(project, helpers)
    entry = rules.rule_files(config)[0]
    heads = [s["heading"] for s in entry["sections"]]
    assert heads == ["", "Build", "Billing", "API", "Export spec"]
    pre, build = entry["sections"][0], entry["sections"][1]
    assert pre["id"] == "CLAUDE.md#L1" and pre["start"] == 1
    assert build["id"] == "CLAUDE.md#L3" and "Not a heading" not in heads
    assert build["end"] == 10  # fence lines belong to Build; the managed block is lines 11-14
    assert all(s["end"] < 11 or s["start"] > 14 for s in entry["sections"])


def test_imports_are_counted_and_fences_ignored(project, helpers):
    text = (
        "# Rules\nSee @docs/big.md for more.\n@docs/other.md\n`@docs/code.md`\n"
        "```\n@docs/f.md\n```\n"
    )
    config = _project(project, helpers, text)
    for name in ("big", "other", "code", "f"):
        helpers.write(project, f"docs/{name}.md", "word " * 400)
    entry = rules.rule_files(config)[0]
    assert [i["path"] for i in entry["imports"]] == ["docs/big.md", "docs/other.md"]
    assert entry["tokens"] == entry["own_tokens"] + 2 * entry["imports"][0]["tokens"]


def test_plan_adds_rules_batch_only_when_over_budget(project, helpers):
    config = _project(project, helpers, budget=5000)
    result = onboard.plan(config)
    assert result["rules"][0]["path"] == "CLAUDE.md"
    assert not any(b["kind"] == "rules" for b in result["batches"])
    config = _project(project, helpers, budget=60)
    helpers.write(project, "docs/billing.md", "refunds above the limit need a manager\n")
    result = onboard.plan(config)
    kinds = [(b["id"], b["kind"]) for b in result["batches"]]
    assert kinds == [("b01", "doc"), ("b02", "rules")]
    source = result["batches"][1]["sources"][0]
    assert source["kind"] == "rules" and len(source["sections"]) == 5
    assert "CLAUDE.md" not in [s["path"] for s in result["batches"][0]["sources"]]


def test_big_import_becomes_a_source(project, helpers):
    config = _project(project, helpers, "# Rules\n@docs/big.md\n@docs/small.md\n", budget=100)
    helpers.write(project, "docs/big.md", "# Big\n" + "word " * 120 + "\n")
    helpers.write(project, "docs/small.md", "tiny\n")
    batch = next(b for b in onboard.plan(config)["batches"] if b["kind"] == "rules")
    assert [s["path"] for s in batch["sources"]] == ["CLAUDE.md", "docs/big.md"]


def test_verify_rules_candidates(project, helpers):
    config = _project(project, helpers)
    plan = onboard.plan(config)
    _candidates(project, helpers, plan, MOVE)
    report = onboard.verify(config)
    assert report["errors"] == [] and report["good"] == 5 and report["rules"] == 5
    path = project / ".pbrain/onboard/candidates/b01.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    ids = [r["id"] for r in rows]

    def errors_for(rows):
        path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
        return onboard.verify(config)["errors"]

    bad = [dict(r) for r in rows]
    bad[0]["action"] = "bogus"
    assert any("action must be one of" in e for e in errors_for(bad))
    bad = [dict(r) for r in rows]
    del bad[3]["target"]
    assert any("missing or empty: target" in e for e in errors_for(bad))
    bad = [dict(r) for r in rows]
    bad[0]["id"] = "CLAUDE.md#L99"
    errs = errors_for(bad)
    assert any("not a section id" in e for e in errs)
    assert any("no candidate for section(s)" in e and ids[0] in e for e in errs)
    assert any("no candidate for section(s)" in e for e in errors_for(rows[1:]))
    assert any("more than one" in e for e in errors_for([*rows, rows[0]]))
    bad = [dict(r) for r in rows]
    bad[1]["quote"] = "words that are not in the file at all"
    assert any("quote not found" in e for e in errors_for(bad))
    low = [dict(r) for r in rows]
    low[2]["confidence"] = "low"
    path.write_text("\n".join(json.dumps(r) for r in low) + "\n", encoding="utf-8")
    assert [d["id"] for d in onboard.verify(config)["doubts"]] == [ids[2]]


def _ready(project, helpers, text=RULE_FILE, name="CLAUDE.md", actions=None):
    config = _project(project, helpers, text, name=name)
    plan = onboard.plan(config)
    _candidates(project, helpers, plan, MOVE if actions is None else actions)
    page = f"---\ntitle: Refund approval\n---\n## Reality\n{BILLING}\n"
    helpers.write(project, "docs/wiki/refund-approval.md", page)
    return config


def test_apply_dry_run_writes_nothing(project, helpers):
    config = _ready(project, helpers)
    result = rules.apply(config)
    assert result["errors"] == [] and result["diffs"]
    assert (project / "CLAUDE.md").read_text(encoding="utf-8") == RULE_FILE
    assert not (project / "docs/specs/export.md").exists()
    assert not (project / "api/CLAUDE.md").exists()
    assert not (project / ".pbrain/onboard/backup").exists()


def test_apply_write_moves_sections_and_links(project, helpers):
    config = _ready(project, helpers)
    result = rules.apply(config, write=True)
    assert result["errors"] == []
    text = (project / "CLAUDE.md").read_text(encoding="utf-8")
    assert BILLING not in text and API not in text and SPEC not in text
    assert "Never delete user data." in text and "Run `pytest -q`" in text
    assert "<!-- pbrain:start -->" in text and "Managed text." in text
    assert text.index("pbrain:end") < text.index("pbrain:moved:start")
    assert (
        "- Before changing billing or refunds: [Refund approval](docs/wiki/refund-approval.md)"
        in text
    )
    assert "- When working in api/: [api/CLAUDE.md](api/CLAUDE.md)" in text
    assert "- Before touching the export feature: [Export spec](docs/specs/export.md)" in text
    assert (project / "docs/specs/export.md").read_text(encoding="utf-8") == (
        f"## Export spec\n{SPEC}\n"
    )
    assert (project / "api/CLAUDE.md").read_text(encoding="utf-8") == f"## API\n{API}\n"
    backup = project / ".pbrain/onboard/backup/CLAUDE.md"
    assert backup.read_text(encoding="utf-8") == RULE_FILE
    assert rules.check_rule_files(load(project), [], everything=True)[0] == []


def test_apply_keeps_low_confidence_and_unapproved_drops(project, helpers):
    actions = {
        "Billing": {**MOVE["Billing"], "confidence": "low"},
        "API": {"action": "drop", "reason": "restates the code"},
        "Export spec": {"action": "drop", "reason": "obsolete"},
    }
    config = _ready(project, helpers, actions=actions)
    result = rules.apply(config, write=True, approve_drop=["CLAUDE.md#L" + "x"])
    text = (project / "CLAUDE.md").read_text(encoding="utf-8")
    assert BILLING in text and API in text and SPEC in text
    assert "pbrain:moved" not in text and result["counts"]["unapproved_drop"] == 2
    entry = rules.rule_files(config)[0]
    export_id = _by_heading(entry)["Export spec"]["id"]
    rules.apply(config, write=True, approve_drop=[export_id])
    text = (project / "CLAUDE.md").read_text(encoding="utf-8")
    assert SPEC not in text and API in text and "pbrain:moved" not in text


def test_nested_rule_file_gets_relative_links_and_existing_block_is_merged(project, helpers):
    nested = "## Local\nIntro line for the folder.\n\n## Billing\n" + BILLING + "\n"
    old = (
        "<!-- pbrain:moved:start -->\n## Read when relevant\n\n"
        "- When old: [Old](../docs/old.md)\n<!-- pbrain:moved:end -->\n"
    )
    helpers.write(project, "docs/old.md", "old\n")
    _project(project, helpers, "# Root\nshort\n")
    helpers.write(project, "docs/wiki/refund-approval.md", f"## Reality\n{BILLING}\n")
    helpers.write(project, "svc/AGENTS.md", nested + old)
    config = load(project)
    plan = onboard.plan(config)
    batch = next(b for b in plan["batches"] if b.get("rule_file") == "svc/AGENTS.md")
    _candidates(project, helpers, plan, {"Billing": MOVE["Billing"]}, batch=batch["id"])
    result = rules.apply(config, write=True)
    assert result["errors"] == [], result
    text = (project / "svc/AGENTS.md").read_text(encoding="utf-8")
    assert "- When old: [Old](../docs/old.md)" in text
    assert "[Refund approval](../docs/wiki/refund-approval.md)" in text
    assert text.count("pbrain:moved:start") == 1 and BILLING not in text
    again = rules.apply(config)  # file changed since the plan
    assert any("changed since the plan" in e for e in again["errors"])


def test_apply_merges_same_target_and_existing_entries(project, helpers):
    two = (
        "## One\nFirst piece of text about export columns and limits here.\n\n"
        "## Two\nSecond piece of text about export columns and limits here.\n"
    )
    config = _project(project, helpers, two, budget=20)
    plan = onboard.plan(config)
    move = {
        "action": "spec",
        "when": "Before export work",
        "title": "Export",
        "target": "docs/specs/e.md",
    }
    _candidates(project, helpers, plan, {"One": move, "Two": move})
    assert rules.apply(config, write=True)["errors"] == []
    text = (project / "CLAUDE.md").read_text(encoding="utf-8")
    assert text.count("- Before export work:") == 1
    spec = (project / "docs/specs/e.md").read_text(encoding="utf-8")
    assert "First piece" in spec and "Second piece" in spec


def test_apply_errors_write_nothing(project, helpers):
    config = _ready(project, helpers)
    (project / "docs/wiki/refund-approval.md").unlink()
    result = rules.apply(config, write=True)
    assert any("target not written yet" in e for e in result["errors"])
    assert (project / "CLAUDE.md").read_text(encoding="utf-8") == RULE_FILE
    assert not (project / "docs/specs/export.md").exists()
    helpers.write(project, "docs/wiki/refund-approval.md", "---\ntitle: x\n---\nother text\n")
    assert any("neither quotes the section" in e for e in rules.apply(config)["errors"])
    # a page in another language traces the section through `sources:` instead of a quote
    helpers.write(
        project,
        "docs/wiki/refund-approval.md",
        "---\ntitle: x\nsources:\n  - CLAUDE.md\n---\nnội dung đã dịch\n",
    )
    assert not any("refund" in e for e in rules.apply(config)["errors"])


def test_apply_cli_exit_codes(project, helpers, run_cli):
    config = _ready(project, helpers)
    code, out, _ = run_cli("--root", project, "onboard", "rules")
    assert code == 0 and "dry run" in out and "+++ b/CLAUDE.md" in out
    code, out, _ = run_cli("--root", project, "onboard", "rules", "--write")
    assert code == 0 and "written" in out
    code, out, _ = run_cli("--root", project, "onboard", "rules", "--write")
    assert code == 1 and "changed since the plan" in out
    assert config.rules.max_tokens == 60


def test_check_broken_moved_link_and_budget_warning(project, helpers):
    config = _project(project, helpers)
    errors, warnings = rules.check_rule_files(config, ["CLAUDE.md"])
    assert errors == [] and "rules: CLAUDE.md" in warnings[0] and "budget 60" in warnings[0]
    assert rules.check_rule_files(config, ["src/app.py"])[1] == []
    assert rules.check_rule_files(config, [], everything=True)[1] != []
    block = (
        "\n<!-- pbrain:moved:start -->\n- When x: [X](docs/gone.md)\n<!-- pbrain:moved:end -->\n"
    )
    helpers.write(project, "CLAUDE.md", "# Short\n" + block)
    errors, _ = rules.check_rule_files(config, [])
    assert errors and "docs/gone.md" in errors[0]
    helpers.write(project, "docs/gone.md", "back\n")
    assert rules.check_rule_files(config, [])[0] == []


def test_pbrain_check_reports_rules(project, helpers, run_cli):
    _project(project, helpers)
    code, out, _ = run_cli("--root", project, "check", "CLAUDE.md")
    assert code == 0 and "WARNING  rules: CLAUDE.md" in out


def test_init_requests_onboarding_when_only_rule_file_is_over_budget(project, helpers):
    from pbrain.init import request_onboarding

    config = _project(project, helpers, budget=5000)
    assert "skipped" in request_onboarding(config)[0]
    config = _project(project, helpers, budget=60)
    lines = request_onboarding(config)
    assert lines[0].startswith("planned  onboarding")
    assert onboard.is_pending(config)


def test_brief_for_rules_batch(project, helpers, run_cli):
    config = _project(project, helpers)
    onboard.plan(config)
    code, out, _ = run_cli("--root", project, "onboard", "brief", "b01")
    assert code == 0 and "`CLAUDE.md#L3`" in out and "candidates/b01.jsonl" in out
    assert '{"id": "CLAUDE.md#L12"' in out


def test_approve_applies_low_confidence_move_and_reports_unknown_ids(project, helpers):
    actions = {"Export spec": {**MOVE["Export spec"], "confidence": "low"}}
    config = _ready(project, helpers, actions=actions)
    result = rules.apply(config)
    assert SPEC not in "".join(d for _, d in result["diffs"]) or "docs/specs" not in str(
        result["files"].keys()
    )
    assert any("--approve" in n and "kept until you decide" in n for n in result["notes"])
    entry = rules.rule_files(config)[0]
    sid = _by_heading(entry)["Export spec"]["id"]
    result = rules.apply(config, write=True, approve=[sid, "CLAUDE.md#L999"])
    assert result["errors"] == []
    assert any("CLAUDE.md#L999" in n and "ignored" in n for n in result["notes"])
    assert (project / "docs/specs/export.md").is_file()
    assert SPEC not in (project / "CLAUDE.md").read_text(encoding="utf-8")


def test_approve_still_needs_target(project, helpers):
    actions = {"Export spec": {**MOVE["Export spec"], "confidence": "low"}}
    config = _ready(project, helpers, actions=actions)
    sid = _by_heading(rules.rule_files(config)[0])["Export spec"]["id"]
    path = project / ".pbrain/onboard/candidates/b01.jsonl"
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
    for r in rows:
        if r["id"] == sid:
            r["target"] = "docs/elsewhere.md"
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    assert rules.apply(config, approve=[sid])["errors"]


def test_over_budget_hint_when_still_over(project, helpers, run_cli):
    actions = {"Export spec": {**MOVE["Export spec"], "confidence": "low"}}
    _ready(project, helpers, actions=actions)
    code, out, _ = run_cli("--root", project, "onboard", "rules")
    assert code == 0
    assert "OVER     CLAUDE.md" in out and "budget 60" in out
    assert "--approve CLAUDE.md#L" in out and "max_tokens" in out
    code, out, _ = run_cli("--root", project, "onboard", "rules", "--write", "--approve", "x")
    assert "OVER" in out and "ignored" in out


GUIDE = (
    "## Think first\nState your assumptions before you start coding anything.\n"
    "Ask when something is unclear instead of guessing silently.\n"
    "Prefer the simplest change that solves the problem at hand.\n"
)


def _dup_project(project, helpers, doc=GUIDE):
    helpers.write(project, "docs/guideline/karpathy.md", "# Guidelines\n\n" + doc.replace("- ", ""))
    text = "Never delete user data.\n\n" + doc.replace("\n", "\n- ", 0)
    return _project(project, helpers, text + "\n## Other\nSomething else entirely unique here.\n")


def test_duplicate_of_existing_file_is_marked_in_plan_and_brief(project, helpers, run_cli):
    config = _dup_project(project, helpers)
    batch = next(b for b in onboard.plan(config)["batches"] if b["kind"] == "rules")
    by = _by_heading(batch["sources"][0])
    assert by["Think first"]["duplicate_of"] == {
        "path": "docs/guideline/karpathy.md",
        "percent": 100,
    }
    assert "duplicate_of" not in by["Other"]
    code, out, _ = run_cli("--root", project, "onboard", "brief", batch["id"])
    assert "duplicate of docs/guideline/karpathy.md (100% of lines)" in out
    assert "`link`" in out


def _rb(plan):
    return next(b["id"] for b in plan["batches"] if b["kind"] == "rules")


def _link(target="docs/guideline/karpathy.md"):
    return {
        "Think first": {
            "action": "link",
            "when": "Before coding",
            "title": "Guidelines",
            "target": target,
        }
    }


def test_verify_rejects_link_with_missing_or_non_covering_target(project, helpers):
    config = _dup_project(project, helpers)
    plan = onboard.plan(config)
    rb = _rb(plan)
    _candidates(project, helpers, plan, _link("docs/nope.md"), batch=rb)
    assert any("does not exist" in e for e in onboard.verify(config)["errors"])
    helpers.write(project, "docs/other.md", "# Other\n\nUnrelated text that says something else.\n")
    _candidates(project, helpers, plan, _link("docs/other.md"), batch=rb)
    assert any("does not hold" in e for e in onboard.verify(config)["errors"])
    _candidates(project, helpers, plan, _link(), batch=rb)
    assert onboard.verify(config)["errors"] == []


def test_rules_write_link_removes_section_without_creating_files(project, helpers, run_cli):
    config = _dup_project(project, helpers)
    plan = onboard.plan(config)
    _candidates(project, helpers, plan, _link(), batch=_rb(plan))
    before = sorted(p.relative_to(project).as_posix() for p in project.rglob("*.md"))
    code, out, _ = run_cli("--root", project, "onboard", "rules", "--write")
    assert code == 0, out
    text = (project / "CLAUDE.md").read_text(encoding="utf-8")
    assert "State your assumptions" not in text and "Something else entirely" in text
    assert "- Before coding: [Guidelines](docs/guideline/karpathy.md)" in text
    after = sorted(
        p.relative_to(project).as_posix() for p in project.rglob("*.md") if ".pbrain" not in p.parts
    )
    assert after == [b for b in before if ".pbrain" not in b]
    assert rules.check_rule_files(load(project), [], everything=True)[0] == []


def test_verified_link_applies_even_with_low_confidence(project, helpers, run_cli):
    config = _dup_project(project, helpers)
    plan = onboard.plan(config)
    actions = _link()
    actions["Think first"]["confidence"] = "low"
    _candidates(project, helpers, plan, actions, batch=_rb(plan))
    assert onboard.verify(config)["errors"] == []
    code, out, _ = run_cli("--root", project, "onboard", "rules", "--write")
    assert code == 0, out
    text = (project / "CLAUDE.md").read_text(encoding="utf-8")
    assert "State your assumptions" not in text
    assert "- Before coding: [Guidelines](docs/guideline/karpathy.md)" in text


def test_keep_with_stray_confidence_is_not_an_error(project, helpers):
    config = _dup_project(project, helpers)
    plan = onboard.plan(config)
    _candidates(project, helpers, plan, {"Other": {"confidence": "medium"}}, batch=_rb(plan))
    assert onboard.verify(config)["errors"] == []
    moving = {"Other": {**_link()["Think first"], "confidence": "medium"}}
    _candidates(project, helpers, plan, moving, batch=_rb(plan))
    assert any("confidence must be high or low" in e for e in onboard.verify(config)["errors"])


def test_target_that_is_also_a_source_keeps_both_changes(project, helpers):
    root_text = f"## Root\nshort root line here.\n\n## API\n{API}\n"
    api_text = f"## Keep\nThe api folder is served by one process only.\n\n## Billing\n{BILLING}\n"
    _project(project, helpers, root_text, budget=20)
    helpers.write(project, "api/CLAUDE.md", api_text)
    helpers.write(project, "docs/wiki/refund-approval.md", f"## Reality\n{BILLING}\n")
    config = load(project)
    plan = onboard.plan(config)
    for batch in plan["batches"]:
        if batch["kind"] == "rules":
            _candidates(project, helpers, plan, MOVE, batch=batch["id"])
    result = rules.apply(config, write=True)
    assert result["errors"] == [], result
    text = (project / "api/CLAUDE.md").read_text(encoding="utf-8")
    assert BILLING not in text  # moved to the wiki: the removal survives
    assert "pbrain:moved:start" in text and "[Refund approval]" in text
    assert "served by one process" in text and API in text  # and the section moved in arrives
    assert text.count("## API") == 1


def test_text_leaving_a_target_does_not_count_as_already_there(project, helpers):
    """api/CLAUDE.md holds the same section it receives, but moves its own copy out."""
    section = f"## API\n{API}\n"
    _project(project, helpers, f"## Root\nshort root line here.\n\n{section}", budget=20)
    helpers.write(project, "api/CLAUDE.md", f"## Keep\nAnother line to keep here.\n\n{section}")
    config = load(project)
    plan = onboard.plan(config)
    out = {"action": "spec", "when": "Before api work", "title": "API", "target": "docs/specs/a.md"}
    for batch in (b for b in plan["batches"] if b["kind"] == "rules"):
        nested = batch["rule_file"] == "CLAUDE.md"
        _candidates(project, helpers, plan, {"API": MOVE["API"] if nested else out}, batch["id"])
    assert rules.apply(config, write=True)["errors"] == []
    assert API in (project / "api/CLAUDE.md").read_text(encoding="utf-8")
