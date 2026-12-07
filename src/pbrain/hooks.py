"""Agent hooks: ``pbrain hook <event>`` reads the hook payload (JSON) on stdin.

Events follow Claude Code's hook contract:

- ``pre-tool-use``  exit 2 with a message on stderr blocks a Write/Edit that rewrites a
  catalogued shared component.
- ``session-start`` prints context: shared knowledge sources and wiki pages that need review.
- ``post-tool-use`` after a Write/Edit of a wiki page: regenerates the index and reference
  blocks (``wikisync``) and tells the agent about missing front matter and unlinked pages.
- ``stop``          once per session, asks the agent to reconcile wiki pages whose covered
  code changed in the working tree, and to add the front matter a changed page lacks.

Codex dispatches its supported events with ``pbrain hook codex``.

Hooks fail open. Any error, missing git, or broken config ends with exit code 0 and no
output, so a hook can never block the real work by mistake.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from . import ecosystem, wiki, wikisync
from .gitutil import changed_files

STATE_DIR = ".pbrain/state"
MAX_LISTED = 12


def _payload() -> dict:
    try:
        raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        data = json.loads(raw) if raw.strip() else {}
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _is_agy(payload: dict) -> bool:
    """True when the hook payload uses Antigravity (agy) camelCase format."""
    return "hookEventName" in payload or "toolCall" in payload or "conversationId" in payload


def pre_tool_use(config, payload: dict) -> int:
    from .reuse import guard

    if _is_agy(payload):
        tool_call = payload.get("toolCall") or {}
        violations = guard.check_edit(config, tool_call.get("name"), tool_call.get("args") or {})
        reply = (
            {"decision": "deny", "reason": "\n".join(violations)}
            if violations
            else {"decision": "allow"}
        )
        print(json.dumps(reply, ensure_ascii=False))
        return 0

    violations = guard.check_edit(config, payload.get("tool_name"), payload.get("tool_input") or {})
    if not violations:
        return 0
    sys.stderr.write("\n".join(violations) + "\n")
    sys.stderr.flush()
    return 2


def session_start(config, payload: dict, *, codex: bool = False) -> int:
    lines = []
    try:  # keep this project on the machine's review page, and the page running
        from . import registry, serve

        registry.remember(config)
        serve.ensure_server()
    except Exception:  # noqa: BLE001 - hooks fail open
        pass
    try:
        ecosystem.sync(config)
        shared = ecosystem.describe(config)
    except Exception:  # noqa: BLE001
        shared = []
    if shared:
        lines.append("Shared knowledge (read its index before inventing a shared rule or control):")
        lines += [f"- {line}" for line in shared]
    try:
        from . import linkmap

        line = linkmap.session_line(config)
        if line:
            lines.append(line)
    except Exception:  # noqa: BLE001
        pass
    try:
        from . import versions

        versions.note_running()
        hint = versions.upgrade_hint(config)
        if hint:
            lines.append(hint)
    except Exception:  # noqa: BLE001
        pass
    try:
        from . import packs

        line = packs.reminder(config)
        if line:
            lines.append(line)
    except Exception:  # noqa: BLE001
        pass
    if config.wiki_dir.is_dir():
        findings, page_count = wiki.lint_wiki(config)
        flagged = sorted(
            {name for _, name, message in findings if "DRIFT" in message or "STALE" in message}
        )
        index = (config.wiki_dir / "index.md").relative_to(config.root).as_posix()
        lines.append(
            f"Project wiki: {index} ({page_count} pages). It holds decisions, business rules and "
            "gotchas that the code does not show; check it before changing a covered area."
        )
        if flagged:
            shown = ", ".join(flagged[:MAX_LISTED]) + (" ..." if len(flagged) > MAX_LISTED else "")
            lines.append(f"Wiki pages needing review ({len(flagged)}): {shown}")
        try:
            from . import onboard

            pending = onboard.reminder(config)
            if pending:
                lines.append(pending)
        except Exception:  # noqa: BLE001
            pass
        try:
            if not wikisync.is_managed(config):
                if page_count:
                    lines.append(
                        "Wiki index is hand-written: "
                        + wikisync.LEGACY_HINT
                        + ". Suggest it to the user; do not run it unasked."
                    )
            elif config.wiki.topics:
                topics = ", ".join(f"{slug} ({title})" for slug, title, _ in config.wiki.topics)
                lines.append(f"Wiki topics: {topics}")
        except Exception:  # noqa: BLE001
            pass
        from . import agentmemory

        if not codex and agentmemory.configured(config.root, _is_agy(payload)):
            lines.append(agentmemory.HINT)
    if _is_agy(payload):
        reply = (
            {"injectSteps": [{"systemMessage": {"systemMessage": "\n".join(lines)}}]}
            if lines
            else {}
        )
        print(json.dumps(reply, ensure_ascii=False))
        return 0
    if lines:
        print("\n".join(lines))
    return 0


def _state_file(config, payload: dict) -> Path:
    raw_id = payload.get("session_id") or payload.get("conversationId") or "default"
    session = "".join(c for c in str(raw_id) if c.isalnum() or c in "-_")
    return config.root / STATE_DIR / f"{session or 'default'}.json"


def stop(config, payload: dict) -> int:
    agy = _is_agy(payload)

    def _silent() -> int:
        if agy:
            print("{}")
        return 0

    if agy:
        if payload.get("continuationActive") or payload.get("terminationReason") in (
            "USER_CANCELED",
            "ERROR",
        ):
            return _silent()
    elif payload.get("stop_hook_active"):
        return 0

    if not config.wiki_dir.is_dir():
        return _silent()
    try:
        wikisync.sync(config)
    except Exception:  # noqa: BLE001 - the reminders below still apply
        pass
    changed = changed_files(config.root)
    if not changed:
        return _silent()
    wiki_dir = config.wiki_dir.relative_to(config.root).as_posix()
    drifting = [page for page in wiki.pages_covering(config, changed) if page.get("drift")]
    problems = {}
    if wikisync.is_managed(config):
        for path in changed:
            name = _wiki_page_name(path, wiki_dir)
            if name is None or not (config.wiki_dir / name).is_file():
                continue
            text = (config.wiki_dir / name).read_text(encoding="utf-8", errors="replace")
            found = wikisync.page_problems(config, wiki.parse_front_matter(text) or {})
            if found:
                problems[name] = found
    if not drifting and not problems:
        return _silent()
    state_file = _state_file(config, payload)
    try:
        reminded = set(json.loads(state_file.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        reminded = set()
    fresh = [page for page in drifting if page["page"] not in reminded]
    fresh_problems = {n: p for n, p in problems.items() if f"sync:{n}" not in reminded}
    if not fresh and not fresh_problems:
        return _silent()
    try:
        state_file.parent.mkdir(parents=True, exist_ok=True)
        marked = {page["page"] for page in fresh} | {f"sync:{n}" for n in fresh_problems}
        state_file.write_text(json.dumps(sorted(reminded | marked)), encoding="utf-8")
    except OSError:
        pass
    lines = []
    if fresh:
        lines += [
            "pbrain: code covered by these wiki pages changed in the working tree:",
            *[
                f"- {wiki_dir}/{page['page']}: {'; '.join(page['drift'])}"
                for page in fresh[:MAX_LISTED]
            ],
            "If the change is yours: re-read each page. "
            "Still accurate -> `pbrain wiki confirm <page>`. "
            "Intent changed with the user's agreement -> update the page (or add a decision "
            "page). Code now differs from the intent -> record it under the page's gaps section "
            "and tell the user. If the change is not yours, say so and carry on.",
        ]
    if fresh_problems:
        lines += [
            "pbrain: these wiki pages cannot be filed in the index:",
            *[
                f"- {wiki_dir}/{name}: {'; '.join(found)}"
                for name, found in list(fresh_problems.items())[:MAX_LISTED]
            ],
            "Add the missing front matter, then run `pbrain wiki sync`.",
        ]
    decision = "continue" if agy else "block"
    print(json.dumps({"decision": decision, "reason": "\n".join(lines)}, ensure_ascii=False))
    return 0


def _wiki_page_name(rel: str, wiki_dir: str) -> str | None:
    """Name of the wiki page at root-relative ``rel``; None for anything else in the wiki."""
    prefix = wiki_dir.rstrip("/") + "/"
    if not rel.startswith(prefix):
        return None
    name = rel[len(prefix) :]
    if "/" in name or not name.endswith(".md") or name in wiki.RESERVED:
        return None
    return name


def _post_tool_context(config, paths: list[str]) -> tuple[list[str], list[str]]:
    """Refresh wiki derivatives once per edit and collect feedback about each affected page."""
    wiki_dir = config.wiki_dir.relative_to(config.root).as_posix()
    prefix = wiki_dir.rstrip("/") + "/"
    names = dict.fromkeys(
        path.removeprefix(prefix)
        for path in paths
        if path.startswith(prefix) and "/" not in path[len(prefix) :] and path.endswith(".md")
    )
    for reserved in ("log.md", "SCHEMA.md"):
        names.pop(reserved, None)
    if not names:
        return [], []
    result = wikisync.sync(config)
    if result.legacy:
        return [], []

    lines = []
    problems = []
    if "index.md" in names and "index.md" in result.changed:
        lines.append(
            "index.md is generated by `pbrain wiki sync`; your edit was overwritten. Edit the "
            "page's front matter (topic, summary, tags) or [wiki.topics] in pbrain.toml "
            "instead."
        )
    pages = [name for name in names if name != "index.md" and (config.wiki_dir / name).is_file()]
    for name in pages:
        page_text = (config.wiki_dir / name).read_text(encoding="utf-8", errors="replace")
        problems.extend(
            f"{name}: {problem}"
            for problem in wikisync.page_problems(config, wiki.parse_front_matter(page_text) or {})
        )
    lines += problems
    if result.changed:
        lines.append(
            f"pbrain wiki sync updated: {', '.join(result.changed)} "
            "(re-read a file before editing it again)"
        )
    if pages:
        graph = wikisync.build(config)
        for name in pages:
            related = wikisync.suggestions(graph, name)
            if related:
                listed = ", ".join(f"{other} ({graph.pages[other].title})" for other in related)
                prefix = f"{name}: " if len(names) > 1 else ""
                lines.append(
                    f"{prefix}This page mentions these pages without linking them; "
                    f"add a line under the last section if they are related: {listed}"
                )
    return lines, problems


def post_tool_use(config, payload: dict) -> int:
    """After a Write/Edit: keep the generated index in step and report what the page lacks."""
    from .reuse import guard

    agy = _is_agy(payload)

    def _silent() -> int:
        if agy:
            print("{}")
        return 0

    args = (payload.get("toolCall") or {}).get("args") if agy else payload.get("tool_input")
    path = guard._first(args if isinstance(args, dict) else {}, "file_path", "Path", "TargetFile")
    rel = guard.relative_path(config, path) if path else None
    if not rel:
        return _silent()
    lines, problems = _post_tool_context(config, [rel])
    if agy:
        # agy's PostToolUse can only answer with ``overwriteResult``, which replaces the tool
        # result: use it only when there is something to say and the write itself succeeded,
        # and keep the original result (agy sends it as ``result``) in front of the note.
        if lines and not payload.get("error"):
            head = payload.get("result")
            if not isinstance(head, str) or not head.strip():
                head = f"The edit to {rel} was applied."
            note = "pbrain hook:"
            if problems:
                note += " this page cannot be filed in the index until you fix it:"
            reply = {"overwriteResult": "\n".join([head, "", note, *lines])}
            print(json.dumps(reply, ensure_ascii=False))
        else:
            print("{}")
    elif problems:
        print(json.dumps({"decision": "block", "reason": "\n".join(lines)}, ensure_ascii=False))
    elif lines:
        reply = {
            "hookSpecificOutput": {
                "hookEventName": "PostToolUse",
                "additionalContext": "\n".join(lines),
            }
        }
        print(json.dumps(reply, ensure_ascii=False))
    return 0


def _codex_patch_paths(config, payload: dict, cwd: Path) -> list[str]:
    """Extract add/update/delete/move targets from Codex's apply_patch input."""
    from .reuse import guard

    tool_input = payload.get("tool_input")
    patch = tool_input.get("command") if isinstance(tool_input, dict) else None
    if payload.get("tool_name") != "apply_patch" or not isinstance(patch, str):
        return []
    patch = patch.replace("\r\n", "\n").strip()
    if not (patch.startswith("*** Begin Patch\n") and patch.endswith("\n*** End Patch")):
        return []
    return [
        rel
        for path in re.findall(
            r"^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+)$", patch, re.MULTILINE
        )
        if (rel := guard.relative_path(config, str(cwd / path.strip())))
    ]


def _run_codex(config, payload: dict) -> int:
    """Dispatch the supported Codex hook events with their native payload and output contract."""
    event = payload.get("hook_event_name")
    cwd = payload.get("cwd")
    session = payload.get("session_id")
    if not isinstance(cwd, str) or not isinstance(session, str) or not session:
        return 0
    cwd = Path(cwd).resolve() if Path(cwd).is_absolute() else None
    if cwd is None or not cwd.is_relative_to(config.root):
        return 0
    if event == "SessionStart":
        return session_start(config, payload, codex=True)
    if event == "Stop":
        return stop(config, payload)
    if event == "PostToolUse":
        paths = _codex_patch_paths(config, payload, cwd)
        lines, _ = _post_tool_context(config, paths)
        if lines:
            reply = {
                "hookSpecificOutput": {
                    "hookEventName": "PostToolUse",
                    "additionalContext": "\n".join(lines),
                }
            }
            print(json.dumps(reply, ensure_ascii=False))
    return 0


EVENTS = {
    "codex": _run_codex,
    "pre-tool-use": pre_tool_use,
    "post-tool-use": post_tool_use,
    "session-start": session_start,
    "stop": stop,
}


def _run(args, config) -> int:
    payload = _payload()
    try:
        return int(EVENTS[args.event](config, payload) or 0)
    except Exception:  # noqa: BLE001 - hooks fail open
        if args.event != "codex" and _is_agy(payload):
            print(json.dumps({"decision": "allow"} if args.event == "pre-tool-use" else {}))
        return 0


def add_parser(subparsers) -> None:
    parser = subparsers.add_parser("hook", help="Run an agent hook (payload on stdin).")
    parser.add_argument("event", choices=sorted(EVENTS))
    parser.set_defaults(func=_run)
