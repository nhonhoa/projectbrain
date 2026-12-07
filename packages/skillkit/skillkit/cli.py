"""skillkit command line: build, check, install, status, port."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from skillkit import __version__, build, config, install


def _repo(args) -> config.Repo:
    return config.load(Path(args.root).resolve() if args.root else None)


def cmd_build(args) -> int:
    repo = _repo(args)
    for skill in build.discover(repo, args.skills):
        changed = build.write(repo, skill)
        for path in changed:
            print(f"wrote     {path}")
        for line in install.refresh_copies(repo, skill):
            print(line)
        if not changed:
            print(f"ok        {skill.name}: up to date")
    return 0


def cmd_check(args) -> int:
    repo = _repo(args)
    problems = []
    for skill in build.discover(repo, args.skills):
        problems += build.diff(repo, skill)
    for line in problems:
        print(line)
    if problems:
        print("skillkit check: built skills differ from their source; run `skillkit build`")
        return 1
    print("skillkit check: ok")
    return 0


def _pairs(repo, args):
    for skill in build.discover(repo, args.skills):
        for name in skill.agents:
            if args.agent and name not in args.agent:
                continue
            yield skill, repo.agents[name]


def missing_requirements(skill, which=shutil.which) -> list[dict]:
    """The ``[[requires]]`` entries of skill.toml whose command is not on PATH."""
    return [r for r in skill.spec.get("requires", []) if which(r["command"]) is None]


def _ask(question: str) -> bool:
    if not sys.stdin.isatty():
        return False
    try:
        return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def _requirements_met(skill, args) -> bool:
    """Missing tool: say how to get it, then ask whether to install the skill anyway."""
    missing = missing_requirements(skill)
    if not missing:
        return True
    for req in missing:
        how = f": {req['install']}" if req.get("install") else ""
        print(f"skill {skill.name} needs `{req['command']}`, not installed on this machine{how}")
    if args.yes or args.dry_run:
        return True
    if _ask(f"Install the {skill.name} skill anyway (it will not work until the tool is there)?"):
        return True
    print(
        f"skipped   {skill.name}: install `{missing[0]['command']}`, then run "
        f"`skillkit install {skill.name}` again (or pass --yes)"
    )
    return False


def cmd_install(args) -> int:
    repo = _repo(args)
    stale = [p for s in build.discover(repo, args.skills) for p in build.diff(repo, s)]
    if stale:
        for line in stale:
            print(line)
        print("skillkit install: run `skillkit build` first")
        return 1
    allowed: dict[str, bool] = {}
    for skill, agent in _pairs(repo, args):
        if skill.name not in allowed:
            allowed[skill.name] = _requirements_met(skill, args)
        if allowed[skill.name]:
            for line in install.install_all(repo, skill, agent, dry_run=args.dry_run):
                print(line)
    for line in install.port_lines(repo):
        print(line)
    return 0


def cmd_status(args) -> int:
    repo = _repo(args)
    bad = 0
    for skill, agent in _pairs(repo, args):
        for st in install.states(skill, agent):
            bad += not st.ok
            note = f"  ({st.note})" if st.note else ""
            print(f"{st.kind:<15}{st.label} [{agent.name}] {st.path}{note}")
    for line in install.port_lines(repo):
        print(line)
    return 1 if bad else 0


def _facts(agent: str) -> str:
    spec = config.KNOWN_AGENTS.get(agent)
    if spec is None:
        return (
            f"unknown agent: find its skill directory and slash-command behaviour in its "
            f"official docs first ({agent} is not in KNOWN_AGENTS)."
        )
    return "\n".join(
        [
            f"- home: {' or '.join(spec['home'])}",
            f"- skills dir: {spec['skills_dir']}",
            f"- docs: {spec['docs']}",
            f"- note: {spec['note']}",
        ]
    )


def cmd_port(args) -> int:
    repo = _repo(args)
    (skill,) = build.discover(repo, [args.skill])
    if args.agent in skill.agents:
        print(f"skillkit: {skill.name} already lists {args.agent}", file=sys.stderr)
        return 2
    text = (Path(__file__).parent / "templates" / "port.md").read_text(encoding="utf-8")
    agent = repo.agents.get(args.agent)
    facts = (
        f"Registered agent. Install directory: {agent.install_dir}."
        if agent else _facts(args.agent)
    )
    for key, value in (
        ("{facts}", facts),
        ("{skill}", skill.name),
        ("{agent}", args.agent),
    ):
        text = text.replace(key, value)
    print(text, end="")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="skillkit", description=__doc__)
    parser.add_argument("--version", action="version", version=f"skillkit {__version__}")
    parser.add_argument("--root", help="repository root (default: nearest skillkit.toml)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser(
        "build", help="render every agent's copy from src/; refresh installed copies"
    )
    p.add_argument("skills", nargs="*")
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("check", help="fail when a built copy differs from its source")
    p.add_argument("skills", nargs="*")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("install", help="link or copy built skills into each agent's skill folder")
    p.add_argument("skills", nargs="*")
    p.add_argument("--agent", action="append", help="only this agent (repeatable)")
    p.add_argument("--dry-run", action="store_true", help="print the plan, change nothing")
    p.add_argument(
        "--yes",
        action="store_true",
        help="install even when a tool the skill needs is missing; never ask",
    )
    p.set_defaults(func=cmd_install)

    p = sub.add_parser("status", help="show what is installed where; exit 1 when anything is off")
    p.add_argument("skills", nargs="*")
    p.add_argument("--agent", action="append")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("port", help="print the procedure to port a skill to another agent")
    p.add_argument("skill")
    p.add_argument("--agent", required=True, help="agent to port to (the one running this)")
    p.set_defaults(func=cmd_port)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (config.ConfigError, build.BuildError) as exc:
        print(f"skillkit: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
