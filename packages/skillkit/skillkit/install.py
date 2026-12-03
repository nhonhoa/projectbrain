"""Install built skills into each agent's skill folder, and report what is installed.

Link agents get a junction (Windows) or symlink to the built folder in the repository. Copy agents
get a real folder with a ``.skillkit.json`` marker naming its source; ``skillkit build`` refreshes
every such copy. A folder skillkit did not create is moved to the backup folder before it is
replaced, never deleted.
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from skillkit.build import Skill, _normalize
from skillkit.config import Agent, Repo

MARKER = ".skillkit.json"


# ------------------------------------------------------------------ links


def is_link(path: Path) -> bool:
    try:
        st = os.lstat(path)
    except OSError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    tag = getattr(st, "st_reparse_tag", 0)
    return tag == getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", -1)


def link_target(path: Path) -> Path | None:
    try:
        target = os.readlink(path)
    except OSError:
        return None
    for prefix in ("\\\\?\\", "\\??\\"):
        if target.startswith(prefix):
            target = target[len(prefix) :]
    return Path(target)


def same_path(a: Path, b: Path) -> bool:
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def make_link(target: Path, link: Path) -> None:
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        os.symlink(target, link, target_is_directory=True)


def remove_link(path: Path) -> None:
    if sys.platform == "win32":
        os.rmdir(path)  # removes the junction or directory symlink, not its target
    else:
        os.unlink(path)


# ------------------------------------------------------------------ copies


def _files(folder: Path) -> dict[str, bytes]:
    return {
        p.relative_to(folder).as_posix(): _normalize(p.read_bytes())
        for p in folder.rglob("*")
        if p.is_file() and p.name != MARKER
    }


def read_marker(folder: Path) -> dict | None:
    try:
        return json.loads((folder / MARKER).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def copy_tree(source: Path, dest: Path) -> None:
    shutil.copytree(source, dest)
    marker = {"source": str(source), "installed": time.strftime("%Y-%m-%dT%H:%M:%S")}
    (dest / MARKER).write_text(json.dumps(marker, indent=2) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ status


@dataclass(frozen=True)
class State:
    skill: str
    agent: str
    path: Path
    kind: str  # linked | link-elsewhere | copy | copy-stale | foreign | missing
    note: str = ""
    name: str = ""  # folder name: the skill's own, or an alias

    @property
    def ok(self) -> bool:
        return self.kind in ("linked", "copy")

    @property
    def label(self) -> str:
        if self.name and self.name != self.skill:
            return f"{self.name} (alias of {self.skill})"
        return self.skill


def _label(skill: Skill, name: str) -> str:
    return skill.name if name == skill.name else f"{name} (alias of {skill.name})"


def _built(skill: Skill, agent: Agent, name: str) -> Path:
    return skill.alias_output(agent.name, name) if name != skill.name else skill.output(agent.name)


def state(skill: Skill, agent: Agent, name: str | None = None) -> State:
    name = name or skill.name
    dest = agent.install_dir / name
    built = _built(skill, agent, name)

    def mk(kind: str, note: str = "") -> State:
        return State(skill.name, agent.name, dest, kind, note, name)

    if is_link(dest):
        target = link_target(dest)
        if target is not None and same_path(target, built):
            if agent.mode == "link":
                return mk("linked")
            return mk("link-elsewhere", f"{agent.name} needs a copy, not a link")
        return mk("link-elsewhere", f"-> {target}")
    if not dest.exists():
        return mk("missing")
    marker = read_marker(dest)
    if marker is None or not same_path(Path(marker.get("source", "")), built):
        return mk("foreign", "not installed by skillkit")
    if agent.mode == "link":
        return mk("copy-stale", f"{agent.name} should be linked")
    if _files(dest) != _files(built):
        return mk("copy-stale", "differs from the build")
    return mk("copy")


def states(skill: Skill, agent: Agent) -> list[State]:
    """State of the skill and of each of its aliases for one agent."""
    return [state(skill, agent, name) for name, _ in skill.outputs(agent.name)]


# ------------------------------------------------------------------ install


def _backup(repo: Repo, agent: Agent, dest: Path) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    target = repo.backup_dir / agent.name / f"{dest.name}-{stamp}"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(dest), str(target))
    return target


def install_all(repo: Repo, skill: Skill, agent: Agent, dry_run: bool = False) -> list[str]:
    """Install the skill and its aliases for one agent; one report line each."""
    return [install(repo, skill, agent, dry_run, name) for name, _ in skill.outputs(agent.name)]


def install(
    repo: Repo, skill: Skill, agent: Agent, dry_run: bool = False, name: str | None = None
) -> str:
    """Bring one skill (or one of its aliases) for one agent to its wanted state; one line."""
    name = name or skill.name
    label = _label(skill, name)
    current = state(skill, agent, name)
    dest, built = current.path, _built(skill, agent, name)
    if current.ok:
        return f"ok        {label} [{agent.name}] {current.kind} {dest}"
    if not built.is_dir():
        return f"skipped   {label} [{agent.name}] not built: run skillkit build"
    steps = []
    if current.kind == "link-elsewhere":
        steps.append("remove link")
    elif current.kind == "copy-stale":
        steps.append("remove old copy")
    elif current.kind == "foreign":
        steps.append(f"move to {repo.backup_dir / agent.name}")
    steps.append("link" if agent.mode == "link" else "copy")
    plan = f"{label} [{agent.name}] {dest}: {', '.join(steps)}"
    if dry_run:
        return f"would     {plan}"
    if current.kind == "link-elsewhere":
        remove_link(dest)
    elif current.kind == "copy-stale":
        shutil.rmtree(dest)
    elif current.kind == "foreign":
        _backup(repo, agent, dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if agent.mode == "link":
        make_link(built, dest)
    else:
        copy_tree(built, dest)
    return f"installed {plan}"


def refresh_copies(repo: Repo, skill: Skill) -> list[str]:
    """After a build: update the copies skillkit installed earlier. Never installs new ones."""
    reports = []
    for name in skill.agents:
        agent = repo.agents[name]
        if agent.mode != "copy":
            continue
        for current in states(skill, agent):
            if current.kind == "copy-stale":
                reports.append(install(repo, skill, agent, name=current.name))
    return reports


# ------------------------------------------------------------------ port detection


def _present(home: Path | None) -> bool:
    return home is not None and home.exists()


def known_home(spec: dict, home: Path, env) -> Path | None:
    """First existing home folder of a KNOWN_AGENTS entry; ``$VAR`` candidates need the variable."""
    for candidate in spec["home"]:
        if candidate.startswith("$"):
            value = env.get(candidate[1:])
            if not value:
                continue
            path = Path(value)
        elif candidate.startswith("~"):
            path = home / candidate[2:]
        else:
            path = Path(candidate)
        if path.exists():
            return path
    return None


def unported(repo: Repo, home: Path | None = None, env=None) -> list[tuple[str, str, list[str]]]:
    """Agents present on this machine that some skill has no build for.

    Returns (agent name, reason, skills). ``reason`` names the agent's home folder.
    """
    from skillkit import build
    from skillkit.config import KNOWN_AGENTS

    home = Path.home() if home is None else home
    env = os.environ if env is None else env
    skills = build.discover(repo)
    found = []
    for name, spec in KNOWN_AGENTS.items():
        if name in repo.agents:
            continue
        where = known_home(spec, home, env)
        if where is not None and skills:
            found.append((name, f"{_tilde(where, home)}", sorted(s.name for s in skills)))
    for name, agent in repo.agents.items():
        if not _present(agent.home):
            continue
        missing = sorted(s.name for s in skills if name not in s.agents)
        if missing:
            found.append((name, _tilde(agent.home, home), missing))
    return found


def _tilde(path: Path, home: Path) -> str:
    try:
        return "~/" + path.relative_to(home).as_posix()
    except ValueError:
        return path.as_posix()


def port_lines(repo: Repo, home: Path | None = None, env=None) -> list[str]:
    return [
        f"port     {name} is installed ({where}) but has no build of: {', '.join(skills)}"
        f"; run: skillkit port <skill> --agent {name}"
        for name, where, skills in unported(repo, home, env)
    ]
