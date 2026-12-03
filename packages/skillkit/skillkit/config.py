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


# agy is a Go program; on Windows it does not load a skill folder reached through a junction, and a
# hard link cannot cross drives, so it gets a refreshed copy.
DEFAULT_AGENTS = {
    "claude": {"install_dir": "~/.claude/skills", "mode": "link", "plugin_manifest": True},
    "agy": {"install_dir": "~/.gemini/config/skills", "mode": "copy"},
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
        agents[name] = Agent(
            name=name,
            install_dir=_expand(spec["install_dir"], root),
            mode=mode,
            plugin_manifest=bool(spec.get("plugin_manifest", False)),
        )
    return Repo(
        root=root,
        skills_dir=_expand(data.get("skills_dir", "skills"), root),
        backup_dir=_expand(data.get("backup_dir", "~/.skillkit/backup"), root),
        agents=agents,
    )
