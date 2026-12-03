import json

import pytest

from pbrain import wiki, wikisync
from pbrain.config import load


def hook(run_cli, stdin, root, event, payload=None, raw=None):
    stdin(raw if raw is not None else json.dumps(payload if payload is not None else {}))
    return run_cli("--root", root, "hook", event)


def write_payload(path, content):
    return {"tool_name": "Write", "tool_input": {"file_path": path, "content": content}}


def test_pre_tool_use_blocks_violation(guarded, run_cli, stdin, bad_js):
    payload = write_payload("src/n.js", bad_js)
    code, _, err = hook(run_cli, stdin, guarded, "pre-tool-use", payload)
    assert code == 2
    assert "Notify" in err


def test_pre_tool_use_allows_clean_edit(guarded, run_cli, stdin):
    payload = write_payload("src/n.js", "const x = 1;\n")
    code, out, err = hook(run_cli, stdin, guarded, "pre-tool-use", payload)
    assert (code, out, err) == (0, "", "")


@pytest.mark.parametrize("raw", ["", "   ", "{not json", "[1, 2]", "null"])
def test_pre_tool_use_bad_payload_is_ignored(guarded, run_cli, stdin, raw):
    code, _, err = hook(run_cli, stdin, guarded, "pre-tool-use", raw=raw)
    assert code == 0 and err == ""


def test_session_start_mentions_wiki_and_drift(drift, run_cli, stdin):
    code, out, _ = hook(run_cli, stdin, drift, "session-start")
    assert code == 0
    assert "Project wiki" in out and "index.md" in out
    assert "needing review" in out and "totals.md" in out


def test_session_start_clean_project_has_no_review_line(project, run_cli, stdin):
    code, out, _ = hook(run_cli, stdin, project, "session-start")
    assert code == 0
    assert "Project wiki" in out
    assert "needing review" not in out


def test_session_start_without_wiki_is_silent(tmp_path, run_cli, stdin):
    code, out, _ = hook(run_cli, stdin, tmp_path, "session-start")
    assert (code, out) == (0, "")


def test_stop_without_changes_is_silent(project, run_cli, stdin):
    code, out, _ = hook(run_cli, stdin, project, "stop", {"session_id": "s1"})
    assert (code, out) == (0, "")


def test_stop_blocks_once_per_session(drift, run_cli, stdin):
    payload = {"session_id": "s1"}
    code, out, _ = hook(run_cli, stdin, drift, "stop", payload)
    assert code == 0
    reply = json.loads(out)
    assert reply["decision"] == "block"
    assert "totals.md" in reply["reason"]
    code, out, _ = hook(run_cli, stdin, drift, "stop", payload)
    assert (code, out) == (0, "")
    # A different session is reminded again.
    _, out, _ = hook(run_cli, stdin, drift, "stop", {"session_id": "s2"})
    assert json.loads(out)["decision"] == "block"


def test_stop_hook_active_is_silent(drift, run_cli, stdin):
    payload = {"session_id": "s1", "stop_hook_active": True}
    code, out, _ = hook(run_cli, stdin, drift, "stop", payload)
    assert (code, out) == (0, "")


def test_stop_unrelated_change_is_silent(project, helpers, run_cli, stdin):
    helpers.write(project, "src/other.py", "x = 1\n")
    code, out, _ = hook(run_cli, stdin, project, "stop", {"session_id": "s1"})
    assert (code, out) == (0, "")


def test_hooks_fail_open_on_internal_error(drift, run_cli, stdin, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(wiki, "pages_covering", boom)
    code, out, _ = hook(run_cli, stdin, drift, "stop", {"session_id": "s1"})
    assert (code, out) == (0, "")


def test_unknown_event_is_rejected_by_argparse(project, run_cli):
    with pytest.raises(SystemExit) as info:
        run_cli("--root", project, "hook", "nope")
    assert info.value.code == 2


def _agy_tool_payload(name, args):
    return {
        "hookEventName": "PreToolUse",
        "conversationId": "conv-1",
        "toolCall": {"id": "t1", "name": name, "args": args},
    }


def test_agy_pre_tool_use_denies_write_file_and_edit_file(guarded, run_cli, stdin, bad_js):
    payload = _agy_tool_payload("write_file", {"Path": "src/n.js", "Content": bad_js})
    code, out, err = hook(run_cli, stdin, guarded, "pre-tool-use", payload)
    assert code == 0 and err == ""
    reply = json.loads(out)
    assert reply["decision"] == "deny"
    assert "Notify" in reply["reason"]

    edit_payload = _agy_tool_payload(
        "edit_file", {"Path": "src/n.js", "Target": "x", "Replacement": bad_js}
    )
    code, out, _ = hook(run_cli, stdin, guarded, "pre-tool-use", edit_payload)
    assert code == 0
    assert json.loads(out)["decision"] == "deny"


def test_agy_pre_tool_use_allows_clean_edit(guarded, run_cli, stdin):
    payload = _agy_tool_payload("write_file", {"Path": "src/n.js", "Content": "const x = 1;\n"})
    code, out, err = hook(run_cli, stdin, guarded, "pre-tool-use", payload)
    assert code == 0 and err == ""
    assert json.loads(out) == {"decision": "allow"}


def test_agy_session_start_outputs_inject_steps(drift, run_cli, stdin):
    payload = {"hookEventName": "SessionStart", "conversationId": "conv-1"}
    code, out, _ = hook(run_cli, stdin, drift, "session-start", payload)
    assert code == 0
    reply = json.loads(out)
    msg = reply["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert "Project wiki" in msg and "totals.md" in msg


def test_agy_session_start_without_wiki_outputs_empty_json(tmp_path, run_cli, stdin):
    payload = {"hookEventName": "SessionStart", "conversationId": "conv-1"}
    code, out, _ = hook(run_cli, stdin, tmp_path, "session-start", payload)
    assert code == 0
    assert json.loads(out) == {}


def test_agy_stop_continues_once_per_conversation(drift, run_cli, stdin):
    payload = {"hookEventName": "Stop", "conversationId": "conv-1"}
    code, out, _ = hook(run_cli, stdin, drift, "stop", payload)
    assert code == 0
    reply = json.loads(out)
    assert reply["decision"] == "continue"
    assert "totals.md" in reply["reason"]

    code, out, _ = hook(run_cli, stdin, drift, "stop", payload)
    assert code == 0
    assert json.loads(out) == {}

    code, out, _ = hook(
        run_cli,
        stdin,
        drift,
        "stop",
        {"hookEventName": "Stop", "conversationId": "conv-2", "continuationActive": True},
    )
    assert code == 0
    assert json.loads(out) == {}


# ------------------------------------------------------------ wiki sync hooks

NEW_PAGE = (
    "---\ntitle: Refunds\ntype: rule\nstatus: active\ntopic: billing\nsummary: x\n---\n"
    "## Intent\nx\n"
)
NO_TOPIC = "---\ntitle: Refunds\ntype: rule\nstatus: active\n---\n## Intent\nx\n"


@pytest.fixture
def managed(project, helpers):
    helpers.write(
        project,
        "pbrain.toml",
        'project = "demo"\n[check]\nruff = false\n[wiki.topics]\nbilling = "Billing"\n',
    )
    page = (project / "docs/wiki/totals.md").read_text(encoding="utf-8")
    page = page.replace("type: concept\n", "type: concept\ntopic: billing\nsummary: x\n", 1)
    helpers.write(project, "docs/wiki/totals.md", page)
    wikisync.sync(load(project), migrate=True)
    return project


def _post(run_cli, stdin, root, path, **extra):
    payload = {"tool_name": "Write", "tool_input": {"file_path": path, **extra}}
    return hook(run_cli, stdin, root, "post-tool-use", payload)


def test_post_tool_use_ignores_non_wiki_file(managed, run_cli, stdin):
    assert _post(run_cli, stdin, managed, "src/app.py")[:2] == (0, "")
    assert _post(run_cli, stdin, managed, "docs/wiki/log.md")[:2] == (0, "")
    assert _post(run_cli, stdin, managed, "docs/wiki/_inbox/x.md")[:2] == (0, "")


def test_post_tool_use_silent_on_legacy_wiki(project, helpers, run_cli, stdin):
    helpers.write(project, "docs/wiki/refunds.md", NEW_PAGE)
    assert _post(run_cli, stdin, project, "docs/wiki/refunds.md")[:2] == (0, "")
    assert "pbrain:index" not in (project / "docs/wiki/index.md").read_text(encoding="utf-8")


def test_post_tool_use_updates_index_for_new_page(managed, helpers, run_cli, stdin):
    helpers.write(managed, "docs/wiki/refunds.md", NEW_PAGE)
    code, out, _ = _post(run_cli, stdin, managed, str(managed / "docs/wiki/refunds.md"))
    assert code == 0
    context = json.loads(out)["hookSpecificOutput"]
    assert context["hookEventName"] == "PostToolUse"
    assert "index.md" in context["additionalContext"]
    assert "refunds.md" in (managed / "docs/wiki/index.md").read_text(encoding="utf-8")


def test_post_tool_use_blocks_page_without_topic(managed, helpers, run_cli, stdin):
    helpers.write(managed, "docs/wiki/refunds.md", NO_TOPIC)
    code, out, _ = _post(run_cli, stdin, managed, "docs/wiki/refunds.md")
    assert code == 0
    reply = json.loads(out)
    assert reply["decision"] == "block"
    assert "refunds.md" in reply["reason"] and "topic" in reply["reason"]


def test_post_tool_use_reports_index_overwrite(managed, helpers, run_cli, stdin):
    index = managed / "docs/wiki/index.md"
    index.write_text(index.read_text(encoding="utf-8") + "\nhand edit\n", encoding="utf-8")
    code, out, _ = _post(run_cli, stdin, managed, "docs/wiki/index.md")
    assert code == 0
    assert "overwritten" in json.loads(out)["hookSpecificOutput"]["additionalContext"]


def _agy_post(path, **extra):
    return {
        "hookEventName": "PostToolUse",
        "conversationId": "c1",
        "toolCall": {"name": "write_file", "args": {"Path": path}},
        **extra,
    }


def test_post_tool_use_agy_reports_page_problems(managed, helpers, run_cli, stdin):
    helpers.write(managed, "docs/wiki/refunds.md", NO_TOPIC)
    payload = _agy_post("docs/wiki/refunds.md", error="", result="Created file.")
    code, out, _ = hook(run_cli, stdin, managed, "post-tool-use", payload)
    assert code == 0
    result = json.loads(out)["overwriteResult"]
    assert result.startswith("Created file.\n")  # the tool's own result is kept
    assert "cannot be filed" in result and "topic" in result


def test_post_tool_use_agy_reports_index_update(managed, helpers, run_cli, stdin):
    helpers.write(managed, "docs/wiki/refunds.md", NEW_PAGE)
    absolute = str(managed / "docs/wiki/refunds.md")  # agy sends an absolute, plain path
    code, out, _ = hook(run_cli, stdin, managed, "post-tool-use", _agy_post(absolute))
    assert code == 0
    result = json.loads(out)["overwriteResult"]
    assert result.startswith("The edit to docs/wiki/refunds.md was applied.")  # no result sent
    assert "index.md" in result and "cannot be filed" not in result
    assert "refunds.md" in (managed / "docs/wiki/index.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("event", "reply"), [("pre-tool-use", {"decision": "allow"}), ("stop", {})]
)
def test_agy_hook_that_crashes_still_answers(project, run_cli, stdin, monkeypatch, event, reply):
    from pbrain import hooks

    def boom(config, payload):
        raise RuntimeError("bug")

    monkeypatch.setitem(hooks.EVENTS, event, boom)
    payload = {"hookEventName": "X", "conversationId": "c1"}
    code, out, _ = hook(run_cli, stdin, project, event, payload)
    assert code == 0 and json.loads(out) == reply
    code, out, _ = hook(run_cli, stdin, project, event, {"session_id": "s1"})  # Claude Code
    assert (code, out) == (0, "")


def test_post_tool_use_agy_stays_quiet_when_nothing_to_say(managed, helpers, run_cli, stdin):
    helpers.write(managed, "docs/wiki/refunds.md", NO_TOPIC)
    failed = _agy_post("docs/wiki/refunds.md", error="exit status 1")
    code, out, _ = hook(run_cli, stdin, managed, "post-tool-use", failed)
    assert code == 0 and json.loads(out) == {}
    code, out, _ = hook(run_cli, stdin, managed, "post-tool-use", _agy_post("src/app.py"))
    assert code == 0 and json.loads(out) == {}
    code, out, _ = hook(run_cli, stdin, managed, "post-tool-use", {"toolCall": {"args": "x"}})
    assert code == 0 and json.loads(out) == {}


@pytest.mark.parametrize(
    "raw", ["", "{not json", "[1]", '{"tool_input": "x"}', '{"tool_input": {}}']
)
def test_post_tool_use_bad_payload_is_ignored(managed, run_cli, stdin, raw):
    code, out, _ = hook(run_cli, stdin, managed, "post-tool-use", raw=raw)
    assert (code, out) == (0, "")


def test_stop_reports_changed_page_without_topic_once(managed, helpers, run_cli, stdin):
    helpers.write(managed, "docs/wiki/refunds.md", NO_TOPIC)
    payload = {"session_id": "s1"}
    code, out, _ = hook(run_cli, stdin, managed, "stop", payload)
    assert code == 0
    reply = json.loads(out)
    assert reply["decision"] == "block"
    assert "cannot be filed in the index" in reply["reason"]
    assert "docs/wiki/refunds.md" in reply["reason"]
    assert "pbrain wiki sync" in reply["reason"]
    assert hook(run_cli, stdin, managed, "stop", payload)[:2] == (0, "")
    _, out, _ = hook(run_cli, stdin, managed, "stop", {"session_id": "s2"})
    assert json.loads(out)["decision"] == "block"


def test_agy_stop_reports_page_problems(managed, helpers, run_cli, stdin):
    helpers.write(managed, "docs/wiki/refunds.md", NO_TOPIC)
    payload = {"hookEventName": "Stop", "conversationId": "c1"}
    _, out, _ = hook(run_cli, stdin, managed, "stop", payload)
    assert json.loads(out)["decision"] == "continue"


def test_session_start_hints_at_legacy_index(project, run_cli, stdin):
    _, out, _ = hook(run_cli, stdin, project, "session-start")
    assert "Wiki index is hand-written" in out and "pbrain wiki sync --migrate" in out
    assert "Wiki topics" not in out


def test_session_start_lists_topics_when_managed(managed, run_cli, stdin):
    _, out, _ = hook(run_cli, stdin, managed, "session-start")
    assert "Wiki topics: billing (Billing)" in out
    assert "hand-written" not in out
