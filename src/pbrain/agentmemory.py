"""Is an agent memory server (agentmemory) configured for the agent running this hook?

The session-start hook uses the answer to tell the agent how the project wiki and the memory
server share the work. Only the agents' own config files are read: no network, no process
probe. A server that is configured but not running is still reported, because the agent then
has the tools and needs the rule; calling them fails harmlessly.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

NAME = "agentmemory"

HINT = (
    "agentmemory is configured for this agent. Split: decisions, business rules and gotchas of "
    "this project go in the wiki (versioned with the code, drift-checked, read by every agent); "
    "agentmemory keeps session history and lessons that hold across projects. A recalled memory "
    "about this project that is still true belongs in the wiki: write the page, do not re-save it."
)


def _home() -> Path:
    return Path.home()


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _servers_match(servers) -> bool:
    """True when a server entry, by name or launch command, is agentmemory and not disabled."""
    if not isinstance(servers, dict):
        return False
    for name, entry in servers.items():
        if isinstance(entry, dict) and entry.get("disabled") is True:
            continue
        launch = json.dumps(entry, ensure_ascii=False) if isinstance(entry, dict) else ""
        if NAME in f"{name} {launch}".lower():
            return True
    return False


def _plugin_enabled(settings) -> bool:
    plugins = settings.get("enabledPlugins") if isinstance(settings, dict) else None
    if not isinstance(plugins, dict):
        return False
    return any(on is True and NAME in str(key).lower() for key, on in plugins.items())


def _same_path(a: str, b: Path) -> bool:
    try:
        return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(str(b)))
    except (TypeError, ValueError):
        return False


def _claude(root: Path, home: Path) -> bool:
    user = _read_json(home / ".claude.json")
    if isinstance(user, dict):
        if _servers_match(user.get("mcpServers")):
            return True
        projects = user.get("projects")
        if isinstance(projects, dict):
            for path, entry in projects.items():
                if _same_path(path, root) and isinstance(entry, dict):
                    if _servers_match(entry.get("mcpServers")):
                        return True
    for settings in (
        home / ".claude" / "settings.json",
        root / ".claude" / "settings.json",
        root / ".claude" / "settings.local.json",
    ):
        if _plugin_enabled(_read_json(settings)):
            return True
    project = _read_json(root / ".mcp.json")
    return isinstance(project, dict) and _servers_match(project.get("mcpServers"))


def _agy(root: Path, home: Path) -> bool:
    for path in (
        home / ".gemini" / "config" / "mcp_config.json",
        home / ".gemini" / "settings.json",
        root / ".gemini" / "settings.json",
    ):
        data = _read_json(path)
        if isinstance(data, dict) and _servers_match(data.get("mcpServers")):
            return True
    return False


def configured(root: Path, agy: bool) -> bool:
    """True when the running agent (Claude Code, or agy when ``agy``) has agentmemory set up."""
    try:
        home = _home()
        return _agy(root, home) if agy else _claude(root, home)
    except Exception:  # noqa: BLE001 - a hook must never fail on someone else's config
        return False
