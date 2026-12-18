"""Load ``pbrain.toml`` from the project root.

Every key is optional. A project with no config file still gets working defaults, so
``pbrain wiki lint`` and ``pbrain cases check`` run anywhere.

Example::

    project = "my-app"
    extends = ["https://github.com/me/my-knowledge"]
    test = "pytest -q"  # how to run this project's tests (shown by `pbrain consumers`)

    [wiki]
    dir = "docs/wiki"
    sections = ["## Intent", "## Reality", "## Gaps", "## Related"]

    [wiki.topics]
    billing = { title = "Billing", summary = "Invoices, rounding and payment terms" }

    [reuse]
    catalog = "tools/reuse_catalog.py"
    roots = ["src"]
"""

from __future__ import annotations

import subprocess
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

CONFIG_NAME = "pbrain.toml"
# Machine-local settings, never committed (a public repo adds it to .gitignore): `extends` here is
# appended to the project's, so a public repo can reach a private shared repo without naming it.
LOCAL_CONFIG_NAME = "pbrain.local.toml"


@dataclass(frozen=True)
class WikiConfig:
    dir: str = "docs/wiki"
    # Headings every page body should contain. Projects may translate them.
    sections: tuple[str, ...] = ("## Intent", "## Reality", "## Gaps", "## Related")
    max_lines: int = 80
    max_age_days: int = 180
    # Language of the words `pbrain wiki sync` writes ("en" or "vi"); empty = guessed from sections.
    lang: str = ""
    # Declared topics as ``(slug, title, summary)``, in index order (``[wiki.topics]``).
    topics: tuple[tuple[str, str, str], ...] = ()


@dataclass(frozen=True)
class CasesConfig:
    dir: str = "docs/wiki/cases"


@dataclass(frozen=True)
class ReuseConfig:
    # Python file exposing REUSE_CATALOG (a sequence of dicts). Empty = no catalog.
    catalog: str = ""
    # Directories scanned for the code index, relative to the project root.
    roots: tuple[str, ...] = ()
    suffixes: tuple[str, ...] = (".py", ".js", ".html")
    skip_parts: tuple[str, ...] = (
        "migrations",
        "tests",
        "__pycache__",
        "node_modules",
        "vendor",
        ".venv",
        "venv",
    )
    # File names (glob) left out of the index, like test modules outside a ``tests`` directory.
    skip_files: tuple[str, ...] = ("test_*.py", "tests_*.py", "*_test.py", "*_tests.py", "tests.py")
    index: str = ".pbrain/reuse_index.sqlite3"
    # JSON file with one-line descriptions per symbol, committed to git. Empty = none.
    summaries: str = ""
    # Extra names too generic to report as duplicates (added to the built-in list).
    common_names: tuple[str, ...] = ()


@dataclass(frozen=True)
class CheckConfig:
    # Run ``ruff check`` on changed Python files when ruff is installed.
    ruff: bool = True


@dataclass(frozen=True)
class RulesConfig:
    # Token budget of one agent rule file (CLAUDE.md, AGENTS.md, GEMINI.md) plus its `@` imports.
    max_tokens: int = 2500


@dataclass(frozen=True)
class PacksConfig:
    # Shared rule packs the project chose (`pbrain packs list`).
    use: tuple[str, ...] = ()
    # Folder of the generated files of the packs that are read on demand.
    dir: str = "docs/agent-rules"
    # Rule files that get the block; empty = those that have it, else the first one present.
    files: tuple[str, ...] = ()
    # `[[packs.override]]` tables: inherited rules this project replaces or drops, with the reason.
    override: tuple[dict, ...] = ()


@dataclass(frozen=True)
class PrivacyConfig:
    # The repo is public: `pbrain check` refuses files that name private terms (`pbrain privacy`).
    public: bool = False
    # Words that look like a private term but are public (e.g. the name of a public tool).
    allow: tuple[str, ...] = ()


@dataclass(frozen=True)
class Config:
    root: Path
    project: str = ""
    # Git URLs or local paths of shared knowledge repos, searched after the project itself.
    extends: tuple[str, ...] = ()
    # Command that runs the project's tests; empty = unknown (`pbrain consumers` then guesses).
    test: str = ""
    wiki: WikiConfig = field(default_factory=WikiConfig)
    cases: CasesConfig = field(default_factory=CasesConfig)
    reuse: ReuseConfig = field(default_factory=ReuseConfig)
    check: CheckConfig = field(default_factory=CheckConfig)
    rules: RulesConfig = field(default_factory=RulesConfig)
    packs: PacksConfig = field(default_factory=PacksConfig)
    privacy: PrivacyConfig = field(default_factory=PrivacyConfig)

    @property
    def wiki_dir(self) -> Path:
        return self.root / self.wiki.dir

    @property
    def cases_dir(self) -> Path:
        return self.root / self.cases.dir


def find_root(start: Path | None = None) -> Path:
    """Nearest ancestor holding ``pbrain.toml``; else the git top level; else ``start``."""
    start = (start or Path.cwd()).resolve()
    for candidate in (start, *start.parents):
        if (candidate / CONFIG_NAME).is_file():
            return candidate
    try:
        done = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            capture_output=True,
            cwd=start,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
        if done.returncode == 0 and done.stdout.strip():
            return Path(done.stdout.strip()).resolve()
    except (OSError, subprocess.TimeoutExpired):
        pass
    return start


def _section(cls, raw: dict):
    """Build a config dataclass from a TOML table, ignoring unknown keys."""
    known = {}
    for name, spec in cls.__dataclass_fields__.items():
        if name in raw:
            value = raw[name]
            known[name] = tuple(value) if isinstance(spec.default, tuple) else value
    return cls(**known)


def _topics(raw) -> tuple[tuple[str, str, str], ...]:
    """``[wiki.topics]``: ``slug = "Title"`` or ``slug = { title = "...", summary = "..." }``."""
    if not isinstance(raw, dict):
        return ()
    topics = []
    for slug, value in raw.items():
        if isinstance(value, dict):
            title, summary = value.get("title") or slug, value.get("summary") or ""
        else:
            title, summary = value or slug, ""
        topics.append((str(slug), str(title), str(summary)))
    return tuple(topics)


def load(root: Path | None = None) -> Config:
    """Read the config of the project at ``root`` (default: discovered from the cwd)."""
    root = find_root(root)
    path = root / CONFIG_NAME
    raw = tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    local_path = root / LOCAL_CONFIG_NAME
    local = tomllib.loads(local_path.read_text(encoding="utf-8")) if local_path.is_file() else {}
    extends = []
    for source in (raw, local):
        value = source.get("extends", ())
        for entry in (value,) if isinstance(value, str) else value:
            if entry not in extends:
                extends.append(entry)
    wiki_raw = raw.get("wiki", {})
    return Config(
        root=root,
        project=str(raw.get("project", "") or root.name),
        extends=tuple(extends),
        test=str(raw.get("test", "") or ""),
        wiki=_section(WikiConfig, {**wiki_raw, "topics": _topics(wiki_raw.get("topics"))}),
        cases=_section(CasesConfig, raw.get("cases", {})),
        reuse=_section(ReuseConfig, raw.get("reuse", {})),
        check=_section(CheckConfig, raw.get("check", {})),
        rules=_section(RulesConfig, raw.get("rules", {})),
        packs=_section(PacksConfig, raw.get("packs", {})),
        privacy=_section(PrivacyConfig, raw.get("privacy", {})),
    )
