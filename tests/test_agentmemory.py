"""agentmemory detection and the session-start hint."""

import json

import pytest

from pbrain import agentmemory


@pytest.fixture
def user(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(agentmemory, "_home", lambda: home)
    return home


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def test_nothing_configured(user, tmp_path):
    assert not agentmemory.configured(tmp_path, agy=False)
    assert not agentmemory.configured(tmp_path, agy=True)


def test_claude_user_mcp_server_by_command(user, tmp_path):
    put(
        user / ".claude.json",
        {"mcpServers": {"mem": {"command": "npx", "args": ["@agentmemory/mcp"]}}},
    )
    assert agentmemory.configured(tmp_path, agy=False)
    assert not agentmemory.configured(tmp_path, agy=True)


def test_claude_project_scoped_server_only_for_that_project(user, tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    put(user / ".claude.json", {"projects": {str(root): {"mcpServers": {"agentmemory": {}}}}})
    assert agentmemory.configured(root, agy=False)
    assert not agentmemory.configured(tmp_path, agy=False)


def test_claude_plugin_enabled_or_disabled(user, tmp_path):
    put(user / ".claude" / "settings.json", {"enabledPlugins": {"agentmemory@agentmemory": False}})
    assert not agentmemory.configured(tmp_path, agy=False)
    put(user / ".claude" / "settings.json", {"enabledPlugins": {"agentmemory@agentmemory": True}})
    assert agentmemory.configured(tmp_path, agy=False)


def test_claude_project_mcp_json(user, tmp_path):
    put(tmp_path / ".mcp.json", {"mcpServers": {"agentmemory": {"command": "x"}}})
    assert agentmemory.configured(tmp_path, agy=False)


def test_agy_mcp_config_respects_disabled(user, tmp_path):
    path = user / ".gemini" / "config" / "mcp_config.json"
    put(path, {"mcpServers": {"agentmemory": {"command": "npx", "disabled": True}}})
    assert not agentmemory.configured(tmp_path, agy=True)
    put(path, {"mcpServers": {"agentmemory": {"command": "npx"}}})
    assert agentmemory.configured(tmp_path, agy=True)


def test_broken_config_is_ignored(user, tmp_path):
    (user / ".claude.json").write_text("{not json", encoding="utf-8")
    put(user / ".claude" / "settings.json", {"enabledPlugins": ["agentmemory"]})
    assert not agentmemory.configured(tmp_path, agy=False)


def _session_start(run_cli, stdin, root, payload=None):
    stdin(json.dumps(payload or {}))
    return run_cli("--root", root, "hook", "session-start")


def test_hint_in_session_start_when_configured(user, project, run_cli, stdin):
    _, out, _ = _session_start(run_cli, stdin, project)
    assert "agentmemory" not in out
    put(user / ".claude" / "settings.json", {"enabledPlugins": {"agentmemory@agentmemory": True}})
    _, out, _ = _session_start(run_cli, stdin, project)
    assert "Project wiki" in out and agentmemory.HINT in out


def test_agy_hint_uses_agy_config(user, project, run_cli, stdin):
    payload = {"hookEventName": "SessionStart", "conversationId": "c1"}
    put(user / ".gemini" / "config" / "mcp_config.json", {"mcpServers": {"agentmemory": {}}})
    _, out, _ = _session_start(run_cli, stdin, project, payload)
    msg = json.loads(out)["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert agentmemory.HINT in msg


def test_no_hint_without_wiki(user, tmp_path, run_cli, stdin):
    put(user / ".claude" / "settings.json", {"enabledPlugins": {"agentmemory@agentmemory": True}})
    _, out, _ = _session_start(run_cli, stdin, tmp_path)
    assert out == ""
