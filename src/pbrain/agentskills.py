"""Agent skills that ``pbrain setup`` installs on a machine where the tool they drive exists.

Only the ``herdr`` skill for now: it is useful to every pbrain user who runs agents in herdr panes,
and useless (its script calls ``herdr``) where herdr is missing, so it is installed only when the
``herdr`` command is on PATH. pbrain does not import skillkit: it ships the copies skillkit built
(``plugins/skills/<skill>/<agent>/skills/<skill>``, bundled into the wheel by ``setup.py``) and
copies them, with a marker, into each agent's skill folder.

A folder pbrain did not create (a skillkit link or copy, a hand-made folder) is never touched.
"""

from __future__ import annotations

import json
import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

MARKER = ".pbrain-skill.json"

# skill name -> the command it needs on PATH
BUNDLED = {"herdr": "herdr"}


@dataclass(frozen=True)
class AgentDir:
    name: str
    home: str  # the agent's config folder: it exists when the agent is installed
    skills: str  # where it looks for global skills


AGENTS = (
    AgentDir("claude", ".claude", ".claude/skills"),
    AgentDir("agy", ".gemini", ".gemini/config/skills"),
    AgentDir("codex", ".codex", ".agents/skills"),
)


def _package_dir() -> Path:
    return Path(__file__).resolve().parent


def bundled_source(skill: str, agent: str) -> Path | None:
    """The built skill folder for ``agent``: inside the wheel, else in a source checkout."""
    candidates = (
        _package_dir() / "_bundled" / skill / agent,
        _package_dir().parents[1] / "plugins" / "skills" / skill / agent / "skills" / skill,
    )
    for folder in candidates:
        if (folder / "SKILL.md").is_file():
            return folder
    return None


def _tree_bytes(folder: Path) -> dict[str, bytes]:
    return {
        p.relative_to(folder).as_posix(): p.read_bytes()
        for p in folder.rglob("*")
        if p.is_file() and p.name != MARKER
    }


def _is_link(path: Path) -> bool:
    """Symlink, or a Windows junction (what ``skillkit install`` makes for Claude Code)."""
    try:
        st = os.lstat(path)
    except OSError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    return getattr(st, "st_reparse_tag", 0) == getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", -1)


def _ours(dest: Path) -> bool:
    if _is_link(dest):
        return False
    try:
        return json.loads((dest / MARKER).read_text(encoding="utf-8")).get("by") == "pbrain"
    except (OSError, ValueError, AttributeError):
        return False


def _copy(source: Path, dest: Path, skill: str) -> None:
    shutil.copytree(source, dest)
    from pbrain import __version__

    marker = {"by": "pbrain", "skill": skill, "pbrain": __version__}
    (dest / MARKER).write_text(json.dumps(marker, indent=2) + "\n", encoding="utf-8")


def install_skill(skill: str, home: Path | None = None, which=shutil.which) -> list[str]:
    """Install or refresh one bundled skill for every agent present; one report line each."""
    home = home or Path.home()
    command = BUNDLED[skill]
    if which(command) is None:
        return [f"skill {skill}: skipped, `{command}` is not installed on this machine"]
    lines = []
    for agent in AGENTS:
        if not (home / agent.home).is_dir():
            continue
        source = bundled_source(skill, agent.name)
        dest = home / agent.skills / skill
        label = f"skill {skill} [{agent.name}]"
        if source is None:
            lines.append(f"{label}: skipped, not bundled with this pbrain")
        elif not dest.exists() and not _is_link(dest):
            dest.parent.mkdir(parents=True, exist_ok=True)
            _copy(source, dest, skill)
            lines.append(f"{label}: installed {dest}")
        elif not _ours(dest):
            lines.append(f"{label}: already installed {dest} (not by pbrain, left as is)")
        elif _tree_bytes(dest) != _tree_bytes(source):
            shutil.rmtree(dest)
            _copy(source, dest, skill)
            lines.append(f"{label}: updated {dest}")
        else:
            lines.append(f"{label}: up to date {dest}")
    return lines


def install_all(home: Path | None = None, which=shutil.which) -> list[str]:
    return [line for skill in BUNDLED for line in install_skill(skill, home, which)]


def uninstall_all(home: Path | None = None) -> list[str]:
    """Remove only the copies pbrain installed."""
    home = home or Path.home()
    removed = []
    for skill in BUNDLED:
        for agent in AGENTS:
            dest = home / agent.skills / skill
            if dest.is_dir() and _ours(dest):
                shutil.rmtree(dest)
                removed.append(os.fspath(dest))
    return removed
