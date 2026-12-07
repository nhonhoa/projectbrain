"""Repository settings and the agent registry.

What differs per agent lives here and nowhere else: where the agent looks for skills, whether it
can load a skill through a directory link, and what packaging it needs besides the skill folder.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

CONFIG_NAME = "skillkit.toml"


@dataclass(frozen=True)
class Agent:
    name: str
    install_dir: Path
    # "link": a junction (Windows) or symlink to the built folder, so edits reach the agent at once.
    # "copy": a real folder refreshed by every `skillkit build`; for agents that cannot load links.
    mode: str
    plugin_manifest: bool = False
    # Folder whose existence shows the agent is installed on this machine.
    home: Path | None = None
    # Extra front matter for the generated alias skills of this agent.
    alias_front_matter: dict = field(default_factory=dict)
    # Placeholder for the user's arguments in an alias body ("" when the agent has none).
    arguments: str = ""
    invocation_prefix: str = "/"


# agy is a Go program; on Windows it does not load a skill folder reached through a junction, and a
# hard link cannot cross drives, so it gets a refreshed copy.
DEFAULT_AGENTS = {
    "claude": {
        "install_dir": "~/.claude/skills",
        "mode": "link",
        "plugin_manifest": True,
        "home": "~/.claude",
        # The alias stays user-invocable as /alias but its description is not loaded into context.
        "alias_front_matter": {"disable-model-invocation": True},
        "arguments": "$ARGUMENTS",
    },
    "agy": {"install_dir": "~/.gemini/config/skills", "mode": "copy", "home": "~/.gemini"},
    "codex": {
        "install_dir": "~/.agents/skills",
        "mode": "copy",
        "home": "~/.codex",
        "home_env": "CODEX_HOME",
        "invocation_prefix": "$",
    },
}

# Agents skillkit can detect but does not build for. Not buildable on purpose: a real port is done
# and tested by the agent itself, guided by `skillkit port`. "home" lists candidate folders; an
# entry like "$CODEX_HOME" is skipped when the variable is unset.
KNOWN_AGENTS = {
    "copilot": {
        "home": ["$COPILOT_HOME", "~/.copilot"],
        "skills_dir": "~/.copilot/skills",
        "docs": "https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills",
        "note": "Reads AGENTS.md and ~/.agents/skills (Claude builds may reach it with "
        "Claude-specific tool names).",
    },
    "opencode": {
        "home": ["~/.config/opencode"],
        "skills_dir": "~/.config/opencode/skills",
        "docs": "https://opencode.ai/docs/skills/",
        "note": "Reads AGENTS.md, ~/.claude/skills and ~/.agents/skills, so Claude builds may "
        "already reach it, with Claude-specific tool names.",
    },
    "grok": {
        "home": ["~/.grok"],
        "skills_dir": "~/.grok/skills",
        "docs": "https://docs.grok.com/build/agents-window/skills",
        "note": "Grok Build (formerly Cursor). Reads AGENTS.md, ~/.claude/skills and "
        "~/.agents/skills, so Claude builds may already reach it, with Claude-specific tool names.",
    },
}


@dataclass(frozen=True)
class Repo:
    root: Path
    skills_dir: Path
    backup_dir: Path
    agents: dict[str, Agent] = field(default_factory=dict)


class ConfigError(Exception):
    pass


def find_root(start: Path | None = None) -> Path:
    here = (start or Path.cwd()).resolve()
    for folder in (here, *here.parents):
        if (folder / CONFIG_NAME).is_file():
            return folder
    raise ConfigError(f"no {CONFIG_NAME} in {here} or its parents")


def _expand(value: str, base: Path) -> Path:
    path = Path(os.path.expandvars(os.path.expanduser(value)))
    return path if path.is_absolute() else base / path


def load(root: Path | None = None) -> Repo:
    root = find_root(root) if root is None or not (root / CONFIG_NAME).is_file() else root
    with open(root / CONFIG_NAME, "rb") as fh:
        data = tomllib.load(fh)
    agents = {}
    overrides = data.get("agents", {})
    for name in sorted(set(DEFAULT_AGENTS) | set(overrides)):
        spec = {**DEFAULT_AGENTS.get(name, {}), **overrides.get(name, {})}
        if "install_dir" not in spec:
            raise ConfigError(f"agent {name}: install_dir is required")
        mode = spec.get("mode", "copy")
        if mode not in ("link", "copy"):
            raise ConfigError(f"agent {name}: mode must be link or copy, not {mode!r}")
        home = spec.get("home")
        env_home = os.environ.get(spec.get("home_env", ""))
        if "home" not in overrides.get(name, {}) and env_home and Path(env_home).exists():
            home = env_home
        agents[name] = Agent(
            name=name,
            install_dir=_expand(spec["install_dir"], root),
            mode=mode,
            plugin_manifest=bool(spec.get("plugin_manifest", False)),
            home=_expand(home, root) if home else None,
            alias_front_matter=dict(spec.get("alias_front_matter", {})),
            arguments=str(spec.get("arguments", "")),
            invocation_prefix=str(spec.get("invocation_prefix", "/")),
        )
    return Repo(
        root=root,
        skills_dir=_expand(data.get("skills_dir", "skills"), root),
        backup_dir=_expand(data.get("backup_dir", "~/.skillkit/backup"), root),
        agents=agents,
    )
