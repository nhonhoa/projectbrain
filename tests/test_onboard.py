import json

from pbrain import onboard
from pbrain.config import load


def _candidate(**fields):
    base = {
        "id": "b01-1",
        "kind": "rule",
        "title": "Refunds need approval",
        "claim": "A refund above the limit needs a manager.",
        "source": "docs/billing.md",
        "quote": "refunds above the limit need a manager",
        "topic": "billing",
        "confidence": "high",
    }
    return json.dumps({**base, **fields})


def test_plan_lists_docs_and_notes_and_skips_wiki_and_copies(project, helpers):
    helpers.write(
        project, "docs/billing.md", "# Billing\n\nRefunds above the limit\nneed a manager.\n"
    )
    helpers.write(
        project, "docs/copy/billing.md", "# Billing\n\nRefunds above the limit\nneed a manager.\n"
    )
    helpers.write(project, "node_modules/x/README.md", "vendored\n")
    helpers.write(project, "CLAUDE.md", "# Agent rules\n")  # read by agents anyway
    helpers.write(
        project, "src/rates.py", "# NOTE: rounded per line because the tax office asks\nX = 1\n"
    )
    result = onboard.plan(load(project), budget=10_000)
    paths = [s["path"] for b in result["batches"] for s in b["sources"]]
    assert "docs/billing.md" in paths
    assert "docs/copy/billing.md" not in paths  # same content as an earlier file
    assert not any(p.startswith(("docs/wiki/", "node_modules/")) for p in paths)
    assert "CLAUDE.md" not in paths
    notes = [s for b in result["batches"] for s in b["sources"] if s["kind"] == "notes"]
    assert notes == [{"path": "src/rates.py", "kind": "notes", "lines": [1], "tokens": 60}]
    assert (project / ".pbrain/onboard/plan.json").is_file()
    assert (project / ".pbrain/onboard/.gitignore").read_text(encoding="utf-8") == "*\n"
    assert result["wiki"]["pages"][0]["page"] == "totals.md"


def test_batches_respect_the_budget_and_keep_kinds_apart():
    items = [
        {"path": "a.md", "kind": "doc", "tokens": 600},
        {"path": "b.md", "kind": "doc", "tokens": 600},
        {"path": "c.md", "kind": "doc", "tokens": 100},
        {"path": "x.py", "kind": "notes", "tokens": 60, "lines": [3]},
    ]
    result = onboard.batches(items, budget=1000)
    assert [(b["id"], b["kind"], [s["path"] for s in b["sources"]]) for b in result] == [
        ("b01", "doc", ["a.md"]),
        ("b02", "doc", ["b.md", "c.md"]),
        ("b03", "notes", ["x.py"]),
    ]


def test_verify_accepts_quotes_across_line_breaks_and_flags_doubts(project, helpers):
    helpers.write(project, "docs/billing.md", "Refunds above the\nlimit need a Manager.\n")
    onboard.plan(load(project))
    helpers.write(
        project,
        ".pbrain/onboard/candidates/b01.jsonl",
        "\n".join(
            [
                _candidate(),
                _candidate(id="b01-2", confidence="low", doubt="code rounds differently"),
                _candidate(id="b01-3", quote="refunds are free for everyone"),
                _candidate(id="b01-4", source="docs/missing.md"),
                _candidate(id="b01-5", kind="essay"),
                _candidate(id="b01-6", source="../outside.md"),
                _candidate(id="b01-7", quote="the limit"),
                '{"id": "b01-8"}',
                "not json",
            ]
        )
        + "\n",
    )
    report = onboard.verify(load(project))
    assert report["good"] == 2
    assert [d["id"] for d in report["doubts"]] == ["b01-2"]
    errors = "\n".join(report["errors"])
    for expected in (
        "b01.jsonl:3: quote not found",
        "b01.jsonl:4: source not found",
        "b01.jsonl:5: kind must be one of",
        "b01.jsonl:6: source not found",
        "b01.jsonl:7: quote too short",
        "b01.jsonl:8: missing or empty",
        "b01.jsonl:9: not a JSON object",
    ):
        assert expected in errors


def test_pending_onboarding_reminds_at_session_start_until_done(tmp_path, helpers, run_cli, stdin):
    helpers.write(tmp_path, "pbrain.toml", "")
    helpers.write(tmp_path, "docs/wiki/SCHEMA.md", "x\n")
    helpers.write(tmp_path, "docs/billing.md", "refunds above the limit need a manager\n")
    onboard.request(load(tmp_path))
    stdin("{}")
    _, out, _ = run_cli("--root", tmp_path, "hook", "session-start")
    assert "onboarding is pending" in out and "1 not read yet" in out
    stdin(json.dumps({"hookEventName": "SessionStart", "conversationId": "c"}))
    _, out, _ = run_cli("--root", tmp_path, "hook", "session-start")
    message = json.loads(out)["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert "pbrain onboard guide" in message
    code, out, _ = run_cli("--root", tmp_path, "onboard", "done")
    assert code == 0 and "closed" in out
    stdin("{}")
    _, out, _ = run_cli("--root", tmp_path, "hook", "session-start")
    assert "onboarding" not in out


def test_guide_and_brief(project, helpers, run_cli):
    code, out, _ = run_cli("--root", project, "onboard", "guide")
    assert code == 0 and "pbrain onboard brief" in out and "haiku" in out and "flash_lite" in out
    helpers.write(project, "docs/billing.md", "refunds above the limit need a manager\n")
    helpers.write(project, "src/rates.py", "# WHY: the tax office checks each line\nX = 1\n")
    onboard.plan(load(project))
    code, out, _ = run_cli("--root", project, "onboard", "brief", "b01")
    assert code == 0
    assert "Batch: `b01`" in out and "- docs/billing.md" in out
    assert ".pbrain/onboard/candidates/b01.jsonl" in out
    assert '{"id": "b01-1"' in out  # literal braces of the example survive formatting
    _, out, _ = run_cli("--root", project, "onboard", "brief", "b02")
    assert "- src/rates.py: lines 1, each with 3 lines around it" in out
    code, out, _ = run_cli("--root", project, "onboard", "brief", "b99")
    assert code == 2 and "unknown batch" in out


def test_cli_status_and_verify_exit_codes(project, helpers, run_cli):
    helpers.write(project, "docs/billing.md", "refunds above the limit need a manager\n")
    assert run_cli("--root", project, "onboard", "plan")[0] == 0
    code, out, _ = run_cli("--root", project, "onboard", "status")
    assert code == 0 and "todo" in out
    helpers.write(project, ".pbrain/onboard/candidates/b01.jsonl", _candidate() + "\n")
    code, out, _ = run_cli("--root", project, "onboard", "verify")
    assert code == 0 and "1 good, 0 error(s)" in out
    _, out, _ = run_cli("--root", project, "onboard", "status")
    assert "1 candidate(s)" in out
    helpers.write(
        project, ".pbrain/onboard/candidates/b02.jsonl", _candidate(quote="x y z w") + "\n"
    )
    code, out, _ = run_cli("--root", project, "onboard", "verify")
    assert code == 1 and "ERROR" in out
