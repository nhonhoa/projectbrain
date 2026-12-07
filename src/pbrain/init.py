"""``pbrain init``: report what a project already has, then install pbrain step by step.

Without flags it only reports. Each flag installs one level, and stopping at any level
leaves a working setup:

- ``--config``      write ``pbrain.toml`` if missing
- ``--wiki``        create the wiki skeleton (SCHEMA.md, index.md, log.md)
- ``--hooks``       install the agent hook runners and register their hooks
- ``--pre-commit``  add ``pbrain check --staged`` to the git pre-commit hook
- ``--rules FILE``  write the agent rules between markers in FILE (e.g. CLAUDE.md)
- ``--all``         config, wiki, hooks and pre-commit
- no flags on a terminal (or ``--yes`` anywhere): a short wizard that detects the project (source
  roots, rules file, git) and asks one yes/no question per step; the default is the common choice
  (everything on, Enter accepts). ``--yes`` takes every default without asking.
- ``--packs NAMES`` choose shared working rule packs (see ``pbrain packs``); the wizard asks too.
- ``--extends URL`` link the project to a shared knowledge repo (repeatable): writes ``extends``,
  fetches the repo and fills in the wiki headings and cases directory from its ``pbrain.toml``.
  On a terminal, ``--config``/``--all`` ask for a repo when none is set (``--no-extends`` skips).
  In a public repo the entry goes to ``pbrain.local.toml`` (git-ignored), never to ``pbrain.toml``.
- ``--public``      mark the repo public: ``[privacy] public = true``, ``pbrain.local.toml`` in
  ``.gitignore``, and a commit-msg hook; ``pbrain check`` then refuses private terms
  (``pbrain privacy``).

Every step is idempotent and never overwrites content it did not write.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tomllib
from importlib import resources
from pathlib import Path

from . import __version__, doclang, ecosystem, pyenv
from . import config as config_module
from .config import CONFIG_NAME, WikiConfig
from .gitutil import git

RUNNER = ".claude/hooks/pbrain_run.py"
SETTINGS = ".claude/settings.json"
AGY_RUNNER = ".agents/hooks/pbrain_run.py"
AGY_HOOKS = ".agents/hooks.json"
CODEX_RUNNER = ".codex/hooks/pbrain_run.py"
CODEX_HOOKS = ".codex/hooks.json"
MARK_START = "<!-- pbrain:start -->"
MARK_END = "<!-- pbrain:end -->"
HOOK_START = "# >>> pbrain >>>"
HOOK_END = "# <<< pbrain <<<"
# Interpreters that can run the shell block added to a git hook.
SHELLS = {"sh", "bash", "dash", "ash", "ksh", "zsh"}
RUN = 'python "$CLAUDE_PROJECT_DIR"/' + RUNNER
AGY_RUN = "python hooks/pbrain_run.py"
AGY_PRE_TOOL_MATCHER = (
    "write_file|edit_file|write_to_file|replace_file_content|multi_replace_file_content"
)

HOOKS = {
    "PreToolUse": {"matcher": "Write|Edit|MultiEdit", "command": f"{RUN} hook pre-tool-use"},
    "PostToolUse": {"matcher": "Write|Edit|MultiEdit", "command": f"{RUN} hook post-tool-use"},
    "SessionStart": {"matcher": "", "command": f"{RUN} hook session-start"},
    "Stop": {"matcher": "", "command": f"{RUN} hook stop"},
}

AGY_HOOKS_SPEC = {
    "PreToolUse": [
        {
            "matcher": AGY_PRE_TOOL_MATCHER,
            "hooks": [{"type": "command", "command": f"{AGY_RUN} hook pre-tool-use"}],
        }
    ],
    "PostToolUse": [
        {
            "matcher": AGY_PRE_TOOL_MATCHER,
            "hooks": [{"type": "command", "command": f"{AGY_RUN} hook post-tool-use"}],
        }
    ],
    "SessionStart": [{"type": "command", "command": f"{AGY_RUN} hook session-start"}],
    "Stop": [{"type": "command", "command": f"{AGY_RUN} hook stop"}],
}

# Codex runs command hooks from the session cwd, which can be a worktree subdirectory.
# Always exit 0: even an older pbrain that rejects "hook codex" must fail open.
CODEX_COMMAND = (
    'root="$(git rev-parse --show-toplevel 2>/dev/null)" || root="$PWD"; '
    f'runner="$root/{CODEX_RUNNER}"; [ -f "$runner" ] || exit 0; '
    'for python in "$PBRAIN_PYTHON" "$root/venv/bin/python" "$root/.venv/bin/python" '
    '"$root/env/bin/python" python3 python; do '
    'if command -v "$python" >/dev/null 2>&1; then '
    '"$python" "$runner" hook codex 2>/dev/null; exit 0; fi; done'
)
CODEX_COMMAND_WINDOWS = (
    '[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false); '
    '$root = (Get-Location).Path; '
    'try { $gitRoot = git rev-parse --show-toplevel 2>$null; '
    'if ($gitRoot) { $root = $gitRoot } } catch { }; '
    'try { '
    f'$runner = Join-Path $root "{CODEX_RUNNER}"; '
    'if (!(Test-Path -LiteralPath $runner -PathType Leaf)) { exit 0 }; '
    '$python = @($env:PBRAIN_PYTHON, "$root/venv/Scripts/python.exe", '
    '"$root/.venv/Scripts/python.exe", "$root/env/Scripts/python.exe") | '
    'Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Leaf) } | '
    'Select-Object -First 1; '
    'if (!$python) { $python = (Get-Command python.exe -CommandType Application '
    '-ErrorAction SilentlyContinue | Select-Object -First 1).Source }; '
    'if ($python) { & $python $runner hook codex 2>$null } } catch { }; exit 0'
)
CODEX_MATCHERS = {
    "SessionStart": "^(startup|resume|clear|compact|fork)$",
    "PostToolUse": "^apply_patch$",
    "Stop": "",
}

COMMIT_MSG_BLOCK = f"""{HOOK_START}
# Public repo: refuse commit messages that name a private term (exit 1). Any other failure (no
# pbrain, an older pbrain without the command) lets the commit through.
python "$(git rev-parse --show-toplevel)/{RUNNER}" privacy msg "$1"
if [ $? -eq 1 ]; then exit 1; fi
{HOOK_END}
"""

PRE_COMMIT_BLOCK = f"""{HOOK_START}
# Verify staged files against the project knowledge. Does nothing if pbrain is not installed.
python "$(git rev-parse --show-toplevel)/{RUNNER}" check --staged || exit 1
{HOOK_END}
"""

CONFIG_TEMPLATE = """# pbrain configuration. Every key is optional.
project = "{project}"

# Shared knowledge repos (git URLs or local paths), searched after this project.
# extends = ["https://github.com/you/your-knowledge"]

[wiki]
dir = "docs/wiki"
{lang_line}
[reuse]
# Python file exposing REUSE_CATALOG; leave empty until the project has shared components.
catalog = ""
# Directories to index for `pbrain reuse` and duplicate detection.
roots = {roots}
"""


def _template(name: str) -> str:
    return resources.files("pbrain").joinpath("templates", name).read_text(encoding="utf-8")


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def report(config) -> list[str]:
    """What exists in the project that pbrain can use or ingest."""
    root = config.root
    lines = [f"Project root: {root}"]
    checks = (
        (CONFIG_NAME, "pbrain config"),
        (config.wiki.dir, "wiki"),
        (config.cases.dir, "behavior cases"),
        (RUNNER, "hook runner"),
        (SETTINGS, "Claude Code settings"),
        (AGY_RUNNER, "agy hook runner"),
        (AGY_HOOKS, "Antigravity (agy) hooks"),
        (CODEX_RUNNER, "Codex hook runner"),
        (CODEX_HOOKS, "Codex hooks"),
        ("CLAUDE.md", "agent rules file"),
        ("AGENTS.md", "agent rules file"),
        ("GEMINI.md", "agent rules file"),
        ("docs", "existing docs (source to ingest)"),
        ("conductor", "conductor tracks (source to ingest)"),
        (_pre_commit_path(root), "git pre-commit hook"),
    )
    for relative, label in checks:
        state = "found" if (root / relative).exists() else "missing"
        lines.append(f"  {state:8} {relative}  ({label})")
    lines.append(f"  extends: {', '.join(config.extends) or 'none'}")
    lines.append(
        "Nothing was changed. Use --config, --wiki, --hooks, --pre-commit, --rules or --all."
    )
    if not config.extends:
        lines.append("To share knowledge with other projects: pbrain init --extends <git URL>.")
    return lines


def install_config(config, roots=(), lang="") -> str:
    path = config.root / CONFIG_NAME
    if path.exists():
        return f"kept     {CONFIG_NAME}"
    _write(
        path,
        CONFIG_TEMPLATE.format(
            project=config.root.name,
            roots=_toml_value(list(roots)),
            lang_line=f"lang = {_toml_value(lang)}" + chr(10) if lang else "",
        ),
    )
    return f"created  {CONFIG_NAME}"


def install_wiki(config) -> list[str]:
    done = []
    for name in ("SCHEMA.md", "index.md", "log.md"):
        path = config.wiki_dir / name
        relative = path.relative_to(config.root).as_posix()
        if path.exists():
            done.append(f"kept     {relative}")
            continue
        text = _template(f"wiki/{name}")
        if name == "index.md":
            from . import wikisync

            # what `pbrain wiki sync` would write, so a fresh wiki passes `pbrain check` in any lang
            text = wikisync.render_index(config, wikisync.build(config))
        shared = _shared_schema(config) if name == "SCHEMA.md" else None
        if shared is not None:
            text = shared
        elif name == "SCHEMA.md":
            if config.wiki.sections != WikiConfig().sections:
                listed = "\n".join(f"- `{section}`" for section in config.wiki.sections)
                text = (
                    f"{text.rstrip()}\n\n## Page headings of this project\n\n"
                    f"Pages use these headings instead of the ones shown above:\n\n{listed}\n"
                )
        _write(path, text)
        done.append(f"created  {relative}")
    return done


def _shared_schema(config) -> str | None:
    """SCHEMA.md of the first ``extends`` repo that has one, so projects follow its conventions."""
    for _source, source_config in ecosystem.source_configs(config):
        candidate = source_config.wiki_dir / "SCHEMA.md"
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8")
    return None


def _toml_value(value) -> str:
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    return json.dumps(value, ensure_ascii=False)


def table_header(table: str) -> re.Pattern:
    """The line opening ``[table]``: spaces and a trailing comment are valid TOML."""
    return re.compile(rf"(?m)^[ \t]*\[[ \t]*{re.escape(table)}[ \t]*\][ \t]*(?:#.*)?$")


def checked_toml(text: str, table: str, key: str, value) -> str:
    """``text`` if it parses and holds ``[table] key = value``; else ValueError, write nothing."""
    try:
        if tomllib.loads(text)[table][key] == value:
            return text
    except (tomllib.TOMLDecodeError, KeyError, TypeError):
        pass
    raise ValueError(
        f"cannot edit {CONFIG_NAME} safely: set {key} = {_toml_value(value)} "
        f"under [{table}] by hand"
    )


def _ensure_key(text: str, table: str, key: str, value) -> tuple[str, bool]:
    """Add ``key = value`` under ``[table]`` unless the key is already there (never overwrites).

    Raises ValueError rather than return text that is not the intended TOML.
    """
    current = tomllib.loads(text).get(table)
    if isinstance(current, dict) and key in current:
        return text, False
    entry = f"{key} = {_toml_value(value)}"
    header = table_header(table).search(text)
    if header is None:
        new = text.rstrip("\n") + f"\n\n[{table}]\n{entry}\n"
    else:
        new = f"{text[: header.end()]}\n{entry}{text[header.end() :]}"
    return checked_toml(new, table, key, value), True


def _ensure_extends(text: str, entry: str) -> tuple[str, bool]:
    """Add a top-level ``extends`` line; an existing uncommented one is left alone."""
    lines = text.split("\n")
    first_table = next((i for i, line in enumerate(lines) if line.lstrip().startswith("[")), None)
    top = lines if first_table is None else lines[:first_table]
    if any(re.match(r"\s*extends\s*=", line) for line in top):
        return text, False
    new = f"extends = {_toml_value([entry])}"
    for i, line in enumerate(top):
        if re.match(r"#\s*extends\s*=", line):
            lines[i] = new
            return "\n".join(lines), True
    if first_table is None:
        lines += ["", new, ""] if text.strip() else [new, ""]
    else:
        lines[first_table:first_table] = [new, ""]
    return "\n".join(lines), True


def link_extends(config, entry: str):
    """Connect the project to a shared knowledge repo; return ``(new config, messages)``.

    Writes ``extends`` into ``pbrain.toml`` (creating it if needed), fetches the repo, then adds
    the wiki headings, page limits and cases directory of the shared repo for every key the
    project has not set itself. Nothing already in ``pbrain.toml`` is overwritten.
    A public repo gets the entry in ``pbrain.local.toml`` instead: the private share is not named
    in anything committed.
    """
    path = config.root / CONFIG_NAME
    created = not path.exists()
    text = (
        CONFIG_TEMPLATE.format(project=config.root.name, roots="[]", lang_line="")
        if created
        else path.read_text(encoding="utf-8")
    )
    messages = [f"created  {CONFIG_NAME}"] if created else []
    if config.privacy.public:
        local = config.root / config_module.LOCAL_CONFIG_NAME
        local_text = local.read_text(encoding="utf-8") if local.exists() else ""
        local_text, added = _ensure_extends(local_text, entry)
        _write(local, local_text)
        name = config_module.LOCAL_CONFIG_NAME
        messages.append(ensure_gitignored(config, name))
    else:
        text, added = _ensure_extends(text, entry)
        name = CONFIG_NAME
    if added:
        messages.append(f"added    extends = {entry} ({name})")
    elif entry not in config.extends:
        messages.append(f"kept     extends in {name} (already set; add {entry} by hand)")
    _write(path, text)
    config = config_module.load(config.root)
    messages += ecosystem.sync(config, force=True)
    shared = [c for s, c in ecosystem.source_configs(config) if s["entry"] == entry]
    if not shared:
        messages.append("skipped  shared defaults: the shared repo is not available (retry sync)")
        return config, messages
    theirs, defaults = shared[0], WikiConfig()
    wanted = [("wiki", "sections", list(theirs.wiki.sections))]
    for key in ("max_lines", "max_age_days"):
        if getattr(theirs.wiki, key) != getattr(defaults, key):
            wanted.append(("wiki", key, getattr(theirs.wiki, key)))
    if theirs.cases.dir == f"{theirs.wiki.dir}/cases":
        # Same layout as the shared repo (cases next to the wiki), but in this project's wiki.
        wanted.append(("cases", "dir", f"{config.wiki.dir}/cases"))
    for table, key, value in wanted:
        try:
            text, changed = _ensure_key(text, table, key, value)
        except ValueError as error:
            messages.append(f"skipped  [{table}] {key}: {error}")
            continue
        if changed:
            messages.append(f"added    [{table}] {key} (from the shared repo)")
    _write(path, text)
    return config_module.load(config.root), messages


def register_hint(config, entry: str) -> list[str]:
    """Say how the project reaches the review page and scans (the registry does it here)."""
    line = str(config.root)
    note = (
        "note     this machine lists the project by itself (~/.pbrain/projects.json: review page,"
        " pbrain scan --all)"
    )
    for source, _config in ecosystem.source_configs(config):
        if source["entry"] == entry and (source["path"] / "review_projects.txt").is_file():
            return [
                f"{note}; review_projects.txt of {source['name']} is deprecated, only for machines"
                f" without the registry (pbrain never edits that repo): {line}"
            ]
    return [note]


def _interactive() -> bool:
    """True only when a person can answer: a terminal on both ends and not a CI run."""
    if os.environ.get("CI"):
        return False
    try:
        return sys.stdin.isatty() and sys.stdout.isatty()
    except (AttributeError, ValueError):
        return False


SKIP_DIRS = {
    "node_modules",
    "venv",
    "env",
    "dist",
    "build",
    "docs",
    "tests",
    "test",
    "scripts",
    "migrations",
    "static",
    "templates",
    "data",
    "certs",
    "site-packages",
}


def detect(root: Path) -> dict:
    """Facts about the project that decide the wizard defaults (read-only, no network)."""
    roots = []
    src = root / "src"
    if src.is_dir():
        roots.append("src")
    for child in sorted(root.iterdir()):
        name = child.name
        if not child.is_dir() or name.startswith((".", "_")) or name in SKIP_DIRS:
            continue
        if name.endswith((".egg-info", ".bak")) or name == "src":
            continue
        if (child / "__init__.py").exists() or (child / "manage.py").exists():
            roots.append(name)
        elif any(
            grandchild.is_dir() and (grandchild / "__init__.py").exists()
            for grandchild in child.iterdir()
            if not grandchild.name.startswith(".")
        ):
            roots.append(name)
    rules = next(
        (n for n in ("CLAUDE.md", "AGENTS.md", "GEMINI.md") if (root / n).exists()),
        "CLAUDE.md",
    )
    return {
        "roots": roots,
        "rules": rules,
        "git": _git_toplevel(root) is not None,
        "docs": (root / "docs").is_dir(),
    }


def _ask(question: str, default: str = "y") -> bool:
    hint = "Y/n" if default == "y" else "y/N"
    answer = input(f"{question} [{hint}] ").strip().lower()
    return default == "y" if not answer else answer.startswith("y")


def _detect_lang(config) -> tuple[str, int]:
    return doclang.detect_language(config.root, config.wiki_dir)


def _wizard(config, assume_yes: bool, no_extends: bool):
    """Ask what to install; return ``(args-like choices, config)``. Defaults are the common case."""
    facts = detect(config.root)
    docs = _onboard_documents(config)
    big = _oversized_rule_files(config)
    choice = {
        "config": True,
        "wiki": True,
        "hooks": True,
        "pre_commit": facts["git"],
        "rules": facts["rules"],
        "roots": facts["roots"],
        "lang": "",
        "lang_docs": 0,
        "extends": None,
        "packs": [],
        "onboard": bool(docs) or bool(big),
    }
    creating = not (config.root / CONFIG_NAME).exists()
    if creating:
        choice["lang"], choice["lang_docs"] = _detect_lang(config)
    if assume_yes:
        return choice
    print(f"pbrain init: {config.root}")
    print("Enter accepts the default in [brackets].")
    print()
    choice["config"] = _ask(f"Create {CONFIG_NAME} (project settings)?")
    if choice["config"] and not (config.root / CONFIG_NAME).exists():
        shown = ", ".join(facts["roots"]) or "none found"
        answer = input(f"  Code folders to index for `pbrain reuse` [{shown}]: ").strip()
        if answer:
            choice["roots"] = [part.strip() for part in answer.split(",") if part.strip()]
        if choice["lang"]:
            answer = input(f"  Language of the wiki pages [{choice['lang']}]: ").strip()
            if answer:
                choice["lang"] = "" if answer.lower() in ("en", "english") else answer
                choice["lang_docs"] = 0
    choice["wiki"] = _ask(f"Create the wiki skeleton ({config.wiki.dir}/)?")
    what = []
    if docs:
        what.append(f"has {len(docs)} document(s) and the wiki is empty")
    if big:
        what.append(f"{', '.join(f['path'] for f in big)} is over its token budget")
    choice["onboard"] = (
        bool(docs or big)
        and choice["wiki"]
        and _ask(
            f"The project {' and '.join(what)}. "
            + " and ".join(
                part
                for part in (
                    "Seed the wiki from the documents" if docs else "",
                    "move knowledge out of the long rule files (a block of links stays behind)"
                    if big
                    else "",
                )
                if part
            )
            + "? "
            "pbrain plans the reading now; your agent does it in its next session with cheap "
            "subagents, and asks you before anything costly."
        )
    )
    choice["hooks"] = _ask(
        "Install agent hooks (.claude/, .agents/ and .codex/)? They remind the agent to read the "
        "wiki and run `pbrain check`."
    )
    if facts["git"]:
        choice["pre_commit"] = _ask("Add `pbrain check --staged` to the git pre-commit hook?")
    else:
        print("  (no git repository: skipping the pre-commit hook)")
    if _ask(f"Write the agent rules into {facts['rules']}?"):
        answer = input(f"  File [{facts['rules']}]: ").strip()
        choice["rules"] = answer or facts["rules"]
    else:
        choice["rules"] = None
    if not config.extends and not no_extends:
        answer = input("Shared knowledge repo (git URL or path, Enter to skip): ").strip()
        choice["extends"] = answer or None
    answer = input(
        "Shared working rules to add (names, comma-separated; see `pbrain packs list`; "
        "Enter to skip): "
    )
    choice["packs"] = [name.strip() for name in answer.split(",") if name.strip()]
    return choice


def _install_claude_hooks(config, runner_text: str) -> list[str]:
    done = []
    runner = config.root / RUNNER
    if not runner.exists() or runner.read_text(encoding="utf-8") != runner_text:
        _write(runner, runner_text)
        done.append(f"wrote    {RUNNER}")
    settings_path = config.root / SETTINGS
    try:
        settings = (
            json.loads(settings_path.read_text(encoding="utf-8")) if settings_path.exists() else {}
        )
    except ValueError:
        return [*done, f"skipped  {SETTINGS}: not valid JSON, register the hooks by hand"]
    hooks = settings.setdefault("hooks", {})
    changed = False
    for event, spec in HOOKS.items():
        groups = hooks.setdefault(event, [])
        commands = [h.get("command", "") for g in groups for h in g.get("hooks", [])]
        if any(RUNNER in command for command in commands):
            continue
        group = {"hooks": [{"type": "command", "command": spec["command"]}]}
        if spec["matcher"]:
            group = {"matcher": spec["matcher"], **group}
        groups.append(group)
        changed = True
    if changed:
        _write(settings_path, json.dumps(settings, ensure_ascii=False, indent=2) + "\n")
        done.append(f"updated  {SETTINGS}")
    return done or [f"kept     {SETTINGS}"]


def _install_agy_hooks(config, runner_text: str) -> list[str]:
    done = []
    runner = config.root / AGY_RUNNER
    if not runner.exists() or runner.read_text(encoding="utf-8") != runner_text:
        _write(runner, runner_text)
        done.append(f"wrote    {AGY_RUNNER}")
    hooks_path = config.root / AGY_HOOKS
    try:
        hooks = json.loads(hooks_path.read_text(encoding="utf-8")) if hooks_path.exists() else {}
    except ValueError:
        return [*done, f"skipped  {AGY_HOOKS}: not valid JSON, register the hooks by hand"]
    if not isinstance(hooks, dict):
        return [*done, f"skipped  {AGY_HOOKS}: expected a JSON object, register the hooks by hand"]
    if hooks.get("pbrain") != AGY_HOOKS_SPEC:
        hooks["pbrain"] = AGY_HOOKS_SPEC
        _write(hooks_path, json.dumps(hooks, ensure_ascii=False, indent=2) + "\n")
        done.append(f"updated  {AGY_HOOKS}")
    return done or [f"kept     {AGY_HOOKS}"]


def _codex_groups(groups: list, matcher: str) -> list:
    """Refresh our runner in place, moving it only when its matcher changed."""
    handler = {
        "type": "command",
        "command": CODEX_COMMAND,
        "commandWindows": CODEX_COMMAND_WINDOWS,
        "timeout": 30,
    }
    merged = []
    installed = False
    for group in groups:
        handlers = []
        for current in group["hooks"]:
            owned = current.get("type") == "command" and any(
                CODEX_RUNNER in value.replace("\\", "/") and "hook codex" in value
                for key in ("command", "commandWindows", "command_windows")
                if isinstance(value := current.get(key), str)
            )
            if not owned:
                handlers.append(current)
            elif not installed and group.get("matcher", "") == matcher:
                handlers.append(handler)
                installed = True
        if handlers or not group["hooks"]:
            merged.append({**group, "hooks": handlers})
    if not installed:
        group = {"hooks": [handler]}
        if matcher:
            group["matcher"] = matcher
        merged.append(group)
    return merged


def _install_codex_hooks(config, runner_text: str) -> list[str]:
    """Add pbrain's matcher groups while keeping existing hook definitions."""
    hooks_path = config.root / CODEX_HOOKS
    try:
        data = json.loads(hooks_path.read_text(encoding="utf-8-sig")) if hooks_path.exists() else {}
        hooks = data.setdefault("hooks", {})
        if not isinstance(hooks, dict):
            raise ValueError("expected a hooks object")
        for groups in hooks.values():
            if not isinstance(groups, list):
                raise ValueError("expected a list of matcher groups")
            for group in groups:
                if not isinstance(group.get("hooks"), list) or not isinstance(
                    group.get("matcher", ""), str
                ):
                    raise ValueError("invalid matcher group")
                for handler in group["hooks"]:
                    if not isinstance(handler.get("type"), str):
                        raise ValueError("expected a handler type")
                    if handler["type"] == "command" and not isinstance(handler.get("command"), str):
                        raise ValueError("expected a command string")
    except (AttributeError, OSError, ValueError):
        return [f"skipped  {CODEX_HOOKS}: invalid hook config, register the hooks by hand"]

    done = []
    runner = config.root / CODEX_RUNNER
    if not runner.exists() or runner.read_text(encoding="utf-8") != runner_text:
        _write(runner, runner_text)
        done.append(f"wrote    {CODEX_RUNNER}")
    changed = False
    for event, matcher in CODEX_MATCHERS.items():
        groups = hooks.setdefault(event, [])
        merged = _codex_groups(groups, matcher)
        if groups != merged:
            hooks[event] = merged
            changed = True
    if changed:
        _write(hooks_path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        done.append(f"updated  {CODEX_HOOKS} (review and trust these hooks in Codex)")
    return done or [f"kept     {CODEX_HOOKS}"]


def install_hooks(config) -> list[str]:
    runner_text = _template("pbrain_run.py")
    done = _install_claude_hooks(config, runner_text) + _install_agy_hooks(config, runner_text)
    return done + _install_codex_hooks(config, runner_text) + hook_environment(config.root)


def _cmd_autorun() -> list[str]:
    """cmd.exe AutoRun commands (Windows registry, user and machine); empty elsewhere."""
    try:
        import winreg
    except ImportError:
        return []
    found = []
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, r"Software\Microsoft\Command Processor") as key:
                value, _ = winreg.QueryValueEx(key, "AutoRun")
        except OSError:
            continue
        if isinstance(value, str) and value.strip():
            found.append(value.strip())
    return found


def _venv_note(root: Path, venv: Path | None) -> list[str]:
    """A project venv without pbrain: the PATH copy cannot import the project's dependencies."""
    if venv is None or os.environ.get("PBRAIN_PYTHON"):
        return []
    if any(pyenv.has_pbrain(python) for python in pyenv.project_pythons(root)):
        return []
    folder = venv.parent.parent.relative_to(root).as_posix()
    python = venv.relative_to(root)
    python = str(python) if os.name == "nt" else python.as_posix()
    return [
        f"note     {folder} has no pbrain: hooks and `pbrain check` use the copy on PATH, which "
        "cannot import this project's dependencies; for behavior cases that import project "
        f'code, install it there: {python} -m pip install "pbrain @ '
        f'git+https://github.com/nhonhoa/projectbrain@v{__version__}" '
        "(and pin it in the project's dev requirements)"
    ]


def hook_environment(root: Path) -> list[str]:
    """Where the installed hooks will find pbrain on this machine, and what would break them."""
    lines = []
    python = shutil.which("python")
    venv = next(
        (
            root / folder / tail
            for folder in pyenv.VENV_FOLDERS
            for tail in pyenv.VENV_PYTHONS
            if (root / folder / tail).is_file()
        ),
        None,
    )
    if os.environ.get("PBRAIN_PYTHON"):
        lines.append(f"hooks    run pbrain with PBRAIN_PYTHON={os.environ['PBRAIN_PYTHON']}")
    elif venv is not None:
        lines.append(
            f"hooks    run pbrain from {venv.relative_to(root).as_posix()} if it has pbrain"
        )
    elif shutil.which("pbrain"):
        lines.append(f"hooks    run pbrain from PATH: {shutil.which('pbrain')}")
    else:
        lines.append(
            "warning  hooks cannot find pbrain on this machine: install it with "
            "`uv tool install` or `pipx install`, put it in the project's venv, or set "
            "PBRAIN_PYTHON. Until then the hooks do nothing."
        )
    lines += _venv_note(root, venv)
    if python is None:
        lines.append("warning  `python` is not on PATH: the hook commands call `python`.")
    for command in _cmd_autorun():
        changes_dir = re.search(r"(^|[\s&|(])(cd|chdir|pushd)\b", command, re.IGNORECASE)
        if changes_dir and not re.match(r"\s*if\b", command, re.IGNORECASE):
            lines.append(
                f"warning  cmd AutoRun changes directory ({command}). Antigravity runs hooks "
                "through `cmd /c`, so its hooks would start in the wrong folder and every file "
                "write would be refused. Make the AutoRun conditional, for example: "
                'if /i "%CD%"=="%USERPROFILE%" (cd /d <folder>)'
            )
    return lines


def ensure_gitignored(config, name: str) -> str:
    """Add ``name`` to the project's ``.gitignore`` unless a line already ignores it."""
    path = config.root / ".gitignore"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if any(line.strip() in (name, f"/{name}") for line in text.splitlines()):
        return f"kept     .gitignore ({name})"
    _write(path, (text.rstrip("\n") + "\n" if text.strip() else "") + f"{name}\n")
    return f"updated  .gitignore ({name}: machine-local, never committed)"


def install_public(config) -> list[str]:
    """Mark the repo public: ``[privacy] public = true``, local config ignored, commit-msg hook."""
    path = config.root / CONFIG_NAME
    created = not path.exists()
    text = (
        CONFIG_TEMPLATE.format(project=config.root.name, roots="[]", lang_line="")
        if created
        else path.read_text(encoding="utf-8")
    )
    try:
        text, added = _ensure_key(text, "privacy", "public", True)
    except ValueError as error:
        return [f"skipped  --public: {error}"]
    _write(path, text)
    steps = [f"created  {CONFIG_NAME}"] if created else []
    steps.append(f"{'added   ' if added else 'kept    '} [privacy] public = true")
    steps.append(ensure_gitignored(config, config_module.LOCAL_CONFIG_NAME))
    config = config_module.load(config.root)
    steps.append(install_commit_msg(config))
    from . import privacy

    if not privacy.load_terms(config):
        steps.append(
            f"next     list private names in ~/.pbrain/{privacy.TERMS_FILE} or in "
            f"{privacy.TERMS_FILE} of your private share "
            f"(extends in {config_module.LOCAL_CONFIG_NAME})"
        )
    steps.append("next     audit what is already there: pbrain privacy scan --history")
    return steps


def install_commit_msg(config) -> str:
    """Public repos only: refuse commit messages naming a private term."""
    if not config.privacy.public:
        return "skipped  commit-msg: the repo is not public"
    return _install_git_hook(config, "commit-msg", COMMIT_MSG_BLOCK)


def install_pre_commit(config) -> str:
    return _install_git_hook(config, "pre-commit", PRE_COMMIT_BLOCK)


def _git_toplevel(root: Path) -> Path | None:
    """Top of the working tree holding ``root`` (a repo, a worktree or a folder below one)."""
    out = (git(root, "rev-parse", "--show-toplevel") or "").strip()
    return Path(out).resolve() if out else None


def _git_hooks_dir(top: Path) -> tuple[Path | None, bool]:
    """``(folder git runs hooks from, whether it belongs to this repository)``.

    Asked from the top level: a relative ``core.hooksPath`` is relative to it, and so is the
    answer of git. A worktree keeps its hooks in the common git dir of the main checkout.
    """
    hooks = (git(top, "rev-parse", "--git-path", "hooks") or "").strip()
    common = (git(top, "rev-parse", "--git-common-dir") or "").strip()
    if not hooks or not common:
        return None, False
    folder = (top / hooks).resolve()
    return folder, any(folder.is_relative_to(base) for base in (top, (top / common).resolve()))


def _pre_commit_path(root: Path) -> str:
    """The pre-commit hook git would run, relative to ``root`` when it is below it."""
    top = _git_toplevel(root)
    folder = _git_hooks_dir(top)[0] if top else None
    if folder is None:
        return ".git/hooks/pre-commit"
    path = folder / "pre-commit"
    root = root.resolve()
    return (path.relative_to(root) if path.is_relative_to(root) else path).as_posix()


def _is_shell_script(text: str) -> bool:
    """True when shell lines can be added: a shell shebang, or a text file without one."""
    if "\0" in text:
        return False
    first = text.split("\n", 1)[0]
    if not first.startswith("#!"):
        return True
    words = first[2:].split()
    if words and words[0].rsplit("/", 1)[-1] == "env":
        words = [w for w in words[1:] if not w.startswith("-") and "=" not in w]
    return bool(words) and words[0].rsplit("/", 1)[-1].removesuffix(".exe") in SHELLS


def _install_git_hook(config, name: str, block: str) -> str:
    """Create the git hook ``name`` or add the pbrain block after its first line; never twice."""
    top = _git_toplevel(config.root)
    folder, ours = _git_hooks_dir(top) if top else (None, False)
    if folder is None:
        return f"skipped  {name}: not a git repository (or git is not available)"
    path = folder / name
    shown = (path.relative_to(top) if path.is_relative_to(top) else path).as_posix()
    # The block locates the runner from the top level; the project may be a folder below it.
    root = config.root.resolve()
    prefix = root.relative_to(top).as_posix() if root.is_relative_to(top) else "."
    runner = RUNNER if prefix == "." else f"{prefix}/{RUNNER}"
    runner = re.sub(r'([\\"$`])', r"\\\1", runner)
    block = block.replace(f"/{RUNNER}", f"/{runner}")
    text = path.read_text(encoding="utf-8", errors="surrogateescape") if path.is_file() else None
    if text is not None and HOOK_START in text:
        if f"/{runner}" in text:
            return f"kept     {shown}"
        return (
            f"skipped  {name}: the pbrain block in {shown} does not run {runner} (another "
            "project of this repository?); add the call for this project by hand"
        )
    if not ours:
        return (
            f"skipped  {name}: git runs hooks from {folder.as_posix()} (core.hooksPath), "
            f"outside the repository; add the pbrain call there by hand if every repository "
            "using it should run it"
        )
    if text is None:
        text, done = "#!/usr/bin/env bash\n" + block, f"created  {shown}"
    elif not _is_shell_script(text):
        first = text.split("\n", 1)[0][:60]
        return (
            f"skipped  {name}: {shown} is not a shell script ({first!r}); "
            f"call `python {runner}` from it by hand"
        )
    else:
        lines = text.split("\n")
        at = 1 if lines and lines[0].startswith("#!") else 0
        lines[at:at] = block.rstrip("\n").split("\n")
        text, done = "\n".join(lines), f"updated  {shown} (pbrain block added after the first line)"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", errors="surrogateescape", newline="\n")
    if done.startswith("created"):
        try:
            path.chmod(0o755)
        except OSError:
            pass
    return done


def install_rules(config, file_name: str) -> str:
    path = config.root / file_name
    block = _template("agent_rules.md").format(wiki_dir=config.wiki.dir, cases_dir=config.cases.dir)
    block = f"{MARK_START}\n{block.rstrip()}\n{MARK_END}"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if MARK_START in text and MARK_END in text:
        head, rest = text.split(MARK_START, 1)
        new = head + block + rest.split(MARK_END, 1)[1]
    else:
        new = (text.rstrip("\n") + "\n\n" if text.strip() else "") + block + "\n"
    if new == text:
        return f"kept     {file_name}"
    _write(path, new)
    return f"updated  {file_name}"


def install_packs(config, names: str) -> list[str]:
    """Choose shared rule packs (``pbrain packs``) from a comma-separated list of names."""
    from . import packs

    try:
        return packs.add(config, [n.strip() for n in names.split(",") if n.strip()])
    except ValueError as error:
        return [f"skipped  packs: {error}"]


def _run(args, config) -> int:
    steps = []
    flags = (
        args.config,
        args.wiki,
        args.hooks,
        args.pre_commit,
        args.rules,
        args.all,
        args.extends,
        args.packs,
        args.onboard,
        args.public,
    )
    roots = ()
    lang, lang_docs = "", 0
    wizard = args.yes or (not any(flags) and _interactive())
    if wizard:
        choice = _wizard(config, args.yes, args.no_extends)
        args.config, args.wiki = choice["config"], choice["wiki"]
        args.hooks, args.pre_commit = choice["hooks"], choice["pre_commit"]
        args.rules = args.rules or choice["rules"]
        args.onboard = args.onboard or choice["onboard"]
        roots = choice["roots"]
        args.packs = args.packs or ",".join(choice["packs"])
        lang, lang_docs = choice["lang"], choice["lang_docs"]
        if choice["extends"]:
            args.extends = [choice["extends"]]
    if args.public:
        steps += install_public(config)
        config = config_module.load(config.root)
    entries = list(args.extends or [])
    if (
        not entries
        and not args.no_extends
        and not wizard
        and (args.config or args.all)
        and not config.extends
        and _interactive()
    ):
        answer = input("Link to a shared knowledge repo? Git URL or path (Enter to skip): ")
        if answer.strip():
            entries.append(answer.strip())
    for entry in entries:
        config, messages = link_extends(config, entry)
        steps += messages + register_hint(config, entry)
    if args.config or args.all:
        creating = not (config.root / CONFIG_NAME).exists()
        if creating and not wizard:
            lang, lang_docs = _detect_lang(config)
        steps.append(install_config(config, roots, lang))
        if creating and lang and lang_docs:
            steps.append(
                f"detected wiki language: {lang} (from {lang_docs} documents); "
                f"change [wiki] lang in {CONFIG_NAME} if wrong"
            )
        config = config_module.load(config.root)  # the wiki and hooks follow what was just written
    if args.wiki or args.all:
        steps += install_wiki(config)
    if args.hooks or args.all:
        steps += install_hooks(config)
    if args.pre_commit or args.all:
        steps.append(install_pre_commit(config))
        if config_module.load(config.root).privacy.public:
            steps.append(install_commit_msg(config_module.load(config.root)))
    if args.rules:
        steps.append(install_rules(config, args.rules))
    if args.packs:
        steps += install_packs(config_module.load(config.root), args.packs)
    if args.onboard:
        steps += request_onboarding(config_module.load(config.root))
    lines = steps or report(config)
    lines += register_project(config)
    if steps and not args.onboard:
        lines += onboard_hint(config)
    if steps and not config_module.load(config.root).packs.use:
        lines.append("next     shared working rules are optional: `pbrain packs list`")
    for line in lines:
        print(line)
    return 0


def _onboard_documents(config) -> list[str]:
    """Documents to seed the wiki from; empty when the wiki already has pages."""
    from . import onboard

    try:
        return onboard.documents(config) if onboard.wiki_is_empty(config) else []
    except OSError:
        return []


def _oversized_rule_files(config) -> list[dict]:
    """Agent rule files over the ``[rules]`` token budget."""
    from . import rules

    try:
        return rules.over_budget(config)
    except OSError:
        return []


def request_onboarding(config) -> list[str]:
    from . import onboard

    if not _onboard_documents(config) and not _oversized_rule_files(config):
        return [
            "skipped  onboarding: no documents to read (or the wiki already has pages), "
            "and no agent rule file over its token budget"
        ]
    result = onboard.request(config)
    return [
        f"planned  onboarding: about {result['tokens']:,} tokens in "
        f"{len(result['batches'])} batch(es) ({onboard.ONBOARD_DIR}/plan.json)",
        "next     open your agent in this project: at session start it is asked to offer the "
        "onboarding (`pbrain onboard guide`); `pbrain onboard done` cancels the reminder",
    ]


def onboard_hint(config) -> list[str]:
    """Point to onboarding when the wiki is still empty but the project has documents."""
    if not config.wiki_dir.is_dir():
        return []
    big = _oversized_rule_files(config)
    if not _onboard_documents(config):
        if not big:
            return []
        names = ", ".join(f["path"] for f in big)
        return [
            f"next     {names} is over its token budget: `pbrain init --onboard` asks your agent "
            "to move knowledge out into linked files (`pbrain onboard guide`)"
        ]
    return [
        "next     the wiki is empty but the project has documents: `pbrain init --onboard` "
        "asks your agent to seed the wiki from them (`pbrain onboard guide`)"
    ]


def register_project(config) -> list[str]:
    """Put a project that has a pbrain.toml on the machine's review page (registry + server)."""
    from . import registry, serve

    if not registry.has_config(config.root):
        return []
    try:
        entry, added = registry.add(config.root)
    except (OSError, ValueError, TimeoutError) as error:
        return [f"registry: not updated ({error})"]
    lines = [
        f"registry: {'added' if added else 'already lists'} {entry['name']} ({registry.path()})"
    ]
    outcome = serve.ensure_server()
    if outcome == "off":
        lines.append("review page: autostart off (PBRAIN_AUTOSERVE=0 or CI); `pbrain serve`")
    elif outcome == "failed":
        lines.append("review page: could not start it; try `pbrain serve --status`")
    else:
        lines.append(f"review page: {serve.url()} (the project is listed there)")
    return lines


def add_parser(subparsers) -> None:
    parser = subparsers.add_parser("init", help="Report on, then install pbrain into a project.")
    parser.add_argument("--config", action="store_true", help=f"Write {CONFIG_NAME} if missing.")
    parser.add_argument("--wiki", action="store_true", help="Create the wiki skeleton.")
    parser.add_argument(
        "--hooks",
        action="store_true",
        help="Install Claude Code, Antigravity (agy) and Codex hooks.",
    )
    parser.add_argument("--pre-commit", action="store_true", help="Add pbrain to git pre-commit.")
    parser.add_argument(
        "--rules", metavar="FILE", help="Write agent rules into FILE between markers."
    )
    parser.add_argument(
        "--packs",
        metavar="NAMES",
        help="Choose shared working rules, comma-separated (`pbrain packs list`).",
    )
    parser.add_argument(
        "--extends",
        metavar="URL",
        action="append",
        help="Link to a shared knowledge repo (git URL or path): write extends, sync, and take "
        "the wiki headings and cases directory from it. Can be repeated.",
    )
    parser.add_argument(
        "--no-extends",
        action="store_true",
        help="Do not ask about a shared knowledge repo on a terminal.",
    )
    parser.add_argument(
        "--yes",
        "-y",
        action="store_true",
        help="Run the wizard without asking: detect the project and take every default.",
    )
    parser.add_argument("--all", action="store_true", help="config + wiki + hooks + pre-commit.")
    parser.add_argument(
        "--public",
        action="store_true",
        help="The repo is public: refuse private terms in files and commit messages, and keep the "
        "private share (extends) in the git-ignored pbrain.local.toml.",
    )
    parser.add_argument(
        "--onboard",
        action="store_true",
        help="Seed the wiki from the project's existing documents: plan the reading now, and "
        "have the agent offer it at its next session start (`pbrain onboard guide`).",
    )
    parser.set_defaults(func=_run)
