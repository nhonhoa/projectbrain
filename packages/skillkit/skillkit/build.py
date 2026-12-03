"""Render each skill's single source into one folder per agent, and check those folders.

Source layout, per skill: ``<skills_dir>/<skill>/src/``

- ``skill.toml``: name, version, agents, description (with per-agent overrides), plugin metadata,
  and ``[[requires]]`` (``command`` on PATH, ``install`` hint) checked by ``skillkit install``.
- ``SKILL.md`` and any other files: shared by every agent. In ``.md`` files a block
  ``<!-- agent: claude -->...<!-- /agent -->`` (several names separated by commas) is kept only
  for the agents it names. Markers on their own lines drop their whole lines.
- ``src/<agent>/``: files only that agent gets; they replace a shared file of the same path.

Output, committed so plugin marketplaces and plain copies work without skillkit:
``<skills_dir>/<skill>/<agent>/skills/<name>/`` and, for agents with a plugin manifest,
``<skills_dir>/<skill>/<agent>/.claude-plugin/plugin.json``.
"""

from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from skillkit.config import Repo

SOURCE_DIR = "src"
SPEC_NAME = "skill.toml"
OPEN_RE = re.compile(r"<!-- agent: ([a-z0-9_, -]+?) -->")
CLOSE = "<!-- /agent -->"


class BuildError(Exception):
    pass


@dataclass(frozen=True)
class Skill:
    name: str
    folder: Path  # <skills_dir>/<skill>
    spec: dict

    @property
    def source(self) -> Path:
        return self.folder / SOURCE_DIR

    @property
    def agents(self) -> list[str]:
        return list(self.spec["agents"])

    def output_root(self, agent: str) -> Path:
        return self.folder / agent

    def output(self, agent: str) -> Path:
        return self.folder / agent / "skills" / self.name


def discover(repo: Repo, names: list[str] | None = None) -> list[Skill]:
    skills = []
    if repo.skills_dir.is_dir():
        for folder in sorted(repo.skills_dir.iterdir()):
            spec_path = folder / SOURCE_DIR / SPEC_NAME
            if not spec_path.is_file():
                continue
            with open(spec_path, "rb") as fh:
                spec = tomllib.load(fh)
            for key in ("name", "version", "description", "agents"):
                if key not in spec:
                    raise BuildError(f"{spec_path}: missing {key}")
            for req in spec.get("requires", []):
                if not isinstance(req, dict) or not req.get("command"):
                    raise BuildError(f"{spec_path}: every [[requires]] needs a command")
            unknown = set(spec["agents"]) - set(repo.agents)
            if unknown:
                raise BuildError(f"{spec_path}: unknown agents {sorted(unknown)}")
            skills.append(Skill(name=spec["name"], folder=folder, spec=spec))
    if names:
        missing = set(names) - {s.name for s in skills}
        if missing:
            raise BuildError(f"no skill named {', '.join(sorted(missing))}")
        skills = [s for s in skills if s.name in names]
    return skills


def select_blocks(text: str, agent: str, known: set[str], where: str = "") -> str:
    """Keep the agent blocks that name ``agent``, drop the others, remove every marker."""
    out = []
    pos = 0
    while True:
        m = OPEN_RE.search(text, pos)
        close_at = text.find(CLOSE, pos)
        if m is None:
            if close_at != -1:
                raise BuildError(f"{where}: {CLOSE} without an opening marker")
            out.append(text[pos:])
            return "".join(out)
        if close_at != -1 and close_at < m.start():
            raise BuildError(f"{where}: {CLOSE} without an opening marker")
        end = text.find(CLOSE, m.end())
        if end == -1:
            raise BuildError(f"{where}: unclosed {m.group(0)}")
        inner_open = OPEN_RE.search(text, m.end(), end)
        if inner_open is not None:
            raise BuildError(f"{where}: agent blocks cannot be nested")
        names = {n.strip() for n in m.group(1).split(",") if n.strip()}
        unknown = names - known
        if unknown:
            raise BuildError(f"{where}: unknown agents {sorted(unknown)} in {m.group(0)}")
        keep = agent in names
        start, body_start, body_end, stop = m.start(), m.end(), end, end + len(CLOSE)
        line_start = text.rfind("\n", 0, start) + 1
        own_lines = (
            text[line_start:start].strip() == ""
            and text.startswith("\n", body_start)
            and text[text.rfind("\n", 0, body_end) + 1 : body_end].strip() == ""
            and (stop == len(text) or text.startswith("\n", stop))
        )
        if own_lines:
            out.append(text[pos:line_start])
            if keep:
                out.append(text[body_start + 1 : text.rfind("\n", 0, body_end) + 1])
            pos = min(stop + 1, len(text))
        else:
            out.append(text[pos:start])
            if keep:
                out.append(text[body_start:body_end])
            pos = stop


def _yaml_str(value: str) -> str:
    return "'" + " ".join(value.split()).replace("'", "''") + "'"


def _description(skill: Skill, agent: str) -> str:
    return skill.spec.get("description_by_agent", {}).get(agent, skill.spec["description"])


def _is_text(data: bytes) -> bool:
    if b"\0" in data:
        return False
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def _normalize(data: bytes) -> bytes:
    """Line endings do not count: git may check text out with CRLF."""
    return data.replace(b"\r\n", b"\n") if _is_text(data) else data


def render(repo: Repo, skill: Skill, agent: str) -> dict[Path, bytes]:
    """Every file the agent's output should contain, keyed by absolute path."""
    known = set(repo.agents)
    shared: dict[str, Path] = {}
    overlay: dict[str, Path] = {}
    for path in sorted(skill.source.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(skill.source)
        if rel.as_posix() == SPEC_NAME:
            continue
        if rel.parts[0] in known:
            if rel.parts[0] == agent and len(rel.parts) > 1:
                overlay[Path(*rel.parts[1:]).as_posix()] = path
            continue
        shared[rel.as_posix()] = path
    files = {**shared, **overlay}
    if "SKILL.md" not in files:
        raise BuildError(f"{skill.source}: SKILL.md is missing")

    out_dir = skill.output(agent)
    result: dict[Path, bytes] = {}
    source_label = skill.source.relative_to(repo.root).as_posix()
    for rel, path in files.items():
        data = path.read_bytes()
        if rel.endswith(".md"):
            text = _normalize(data).decode("utf-8")
            text = select_blocks(text, agent, known, where=str(path))
            if rel == "SKILL.md":
                if text.startswith("---\n"):
                    raise BuildError(f"{path}: front matter comes from {SPEC_NAME}; remove it")
                head = (
                    f"---\nname: {skill.name}\n"
                    f"description: {_yaml_str(_description(skill, agent))}\n---\n\n"
                    f"<!-- Generated by skillkit from {source_label} for {agent}. "
                    f"Edit the source, then run `skillkit build`. -->\n\n"
                )
                text = head + text.lstrip("\n")
            data = text.encode("utf-8")
        result[out_dir / rel] = data

    if repo.agents[agent].plugin_manifest and "plugin" in skill.spec:
        plugin = skill.spec["plugin"]
        manifest = {
            "name": skill.name,
            "version": skill.spec["version"],
            "description": plugin.get("description", _description(skill, agent)),
        }
        for key in ("author", "license", "keywords"):
            if key in plugin:
                manifest[key] = plugin[key]
        path = skill.output_root(agent) / ".claude-plugin" / "plugin.json"
        result[path] = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    return result


def _managed_files(skill: Skill, agent: str) -> set[Path]:
    """Files currently in the agent's output that skillkit owns (and may delete)."""
    found = set()
    out = skill.output(agent)
    if out.is_dir():
        found |= {p for p in out.rglob("*") if p.is_file()}
    manifest = skill.output_root(agent) / ".claude-plugin" / "plugin.json"
    if manifest.is_file():
        found.add(manifest)
    return found


def diff(repo: Repo, skill: Skill) -> list[str]:
    """Differences between the committed output and a fresh render; empty when in sync."""
    problems = []
    for agent in skill.agents:
        expected = render(repo, skill, agent)
        for path, data in sorted(expected.items()):
            rel = path.relative_to(repo.root).as_posix()
            if not path.is_file():
                problems.append(f"missing  {rel}")
            elif _normalize(path.read_bytes()) != _normalize(data):
                problems.append(f"changed  {rel}")
        for path in sorted(_managed_files(skill, agent) - set(expected)):
            problems.append(f"extra    {path.relative_to(repo.root).as_posix()}")
    for child in sorted(skill.folder.iterdir()):
        if (
            child.is_dir()
            and child.name not in (SOURCE_DIR, *skill.agents)
            and (child.name in repo.agents)
        ):
            problems.append(
                f"extra    {child.relative_to(repo.root).as_posix()}/ (agent not listed)"
            )
    return problems


def write(repo: Repo, skill: Skill) -> list[str]:
    """Write the outputs of every agent of the skill; returns the paths that changed."""
    changed = []
    for agent in skill.agents:
        expected = render(repo, skill, agent)
        for path, data in sorted(expected.items()):
            if path.is_file() and _normalize(path.read_bytes()) == _normalize(data):
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            changed.append(path.relative_to(repo.root).as_posix())
        for path in sorted(_managed_files(skill, agent) - set(expected)):
            path.unlink()
            changed.append(f"{path.relative_to(repo.root).as_posix()} (removed)")
        out = skill.output(agent)
        for folder in sorted((p for p in out.rglob("*") if p.is_dir()), reverse=True):
            if not any(folder.iterdir()):
                folder.rmdir()
    return changed
