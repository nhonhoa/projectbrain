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

    @property
    def ok(self) -> bool:
        return self.kind in ("linked", "copy")


def state(skill: Skill, agent: Agent) -> State:
    dest = agent.install_dir / skill.name
    built = skill.output(agent.name)
    if is_link(dest):
        target = link_target(dest)
        if target is not None and same_path(target, built):
            kind = "linked" if agent.mode == "link" else "link-elsewhere"
            note = "" if agent.mode == "link" else f"{agent.name} needs a copy, not a link"
            return State(skill.name, agent.name, dest, kind, note)
        return State(skill.name, agent.name, dest, "link-elsewhere", f"-> {target}")
    if not dest.exists():
        return State(skill.name, agent.name, dest, "missing")
    marker = read_marker(dest)
    if marker is None or not same_path(Path(marker.get("source", "")), built):
        return State(skill.name, agent.name, dest, "foreign", "not installed by skillkit")
    if agent.mode == "link":
        return State(skill.name, agent.name, dest, "copy-stale", f"{agent.name} should be linked")
    if _files(dest) != _files(built):
        return State(skill.name, agent.name, dest, "copy-stale", "differs from the build")
    return State(skill.name, agent.name, dest, "copy")


# ------------------------------------------------------------------ install


def _backup(repo: Repo, agent: Agent, dest: Path) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    target = repo.backup_dir / agent.name / f"{dest.name}-{stamp}"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(dest), str(target))
    return target


def install(repo: Repo, skill: Skill, agent: Agent, dry_run: bool = False) -> str:
    """Bring one skill for one agent to its wanted state; returns a one-line report."""
    current = state(skill, agent)
    dest, built = current.path, skill.output(agent.name)
    if current.ok:
        return f"ok        {skill.name} [{agent.name}] {current.kind} {dest}"
    if not built.is_dir():
        return f"skipped   {skill.name} [{agent.name}] not built: run skillkit build"
    steps = []
    if current.kind == "link-elsewhere":
        steps.append("remove link")
    elif current.kind == "copy-stale":
        steps.append("remove old copy")
    elif current.kind == "foreign":
        steps.append(f"move to {repo.backup_dir / agent.name}")
    steps.append("link" if agent.mode == "link" else "copy")
    plan = f"{skill.name} [{agent.name}] {dest}: {', '.join(steps)}"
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
        current = state(skill, agent)
        if current.kind == "copy-stale":
            reports.append(install(repo, skill, agent))
    return reports
