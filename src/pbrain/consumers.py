"""Who uses a shared package: a consumers registry built by scanning the registered projects.

A *shared package* is a Python package whose source lives in one registered project (a
``pyproject.toml`` with ``[project] name``, at the repo root or under ``packages/<dir>/``). When it
changes, the maintainer needs to know which projects pin it, which version each one has installed,
where it is used, and how to run that project's tests. Everything is read from files, with no
subprocess apart from ``git ls-files`` and no network:

- pins: ``requirements*.txt`` (and files they ``-r`` include, one level) and ``pyproject.toml``;
- installed: ``*.dist-info`` in the project's virtualenv;
- usages: imports in ``.py``, static paths and quoted names in templates, scripts and styles,
  comments excluded;
- copies: files carrying a ``ported-from: <package> [<file>] [@<version>]`` comment;
- test command: ``test = "..."`` in the project's ``pbrain.toml``, else a guess.

What scanning cannot see (use over HTTP, other machines, unregistered repos) goes in the
machine-local ``~/.pbrain/consumers.toml``, never in a repo::

    [[consumer]]
    package = "ui-kit"
    name = "billing-portal"
    where = "other machine / over HTTP"
    test = "manual smoke test of the login page"
"""

from __future__ import annotations

import codecs
import json
import os
import re
import sys
import tomllib
from pathlib import Path

from . import config as config_module
from . import registry
from .gitutil import git
from .pyenv import VENV_FOLDERS
from .reuse.extract import JS_COMMENT

MANUAL_FILE = "consumers.toml"
MAX_LISTED = 20  # files listed per usage summary (the total is kept)
MAX_BYTES = 1_000_000  # larger files are not read
MAX_WALKED = 20000  # bound of the no-git fallback
MAX_NAMES = 5  # project names in the `pbrain check` warning
TEXT_SUFFIXES = frozenset(
    ".py .html .htm .js .mjs .ts .css .scss .txt .jinja .jinja2 .j2 .tpl .vue".split()
)
SKIP_DIRS = frozenset(
    ".git node_modules venv .venv env __pycache__ site-packages dist build .tox .mypy_cache".split()
)


def package_name(name: str) -> str:
    """PEP 503 name: lowercase, runs of ``-_.`` become ``-``."""
    return re.sub(r"[-_.]+", "-", name.strip()).lower()


# ------------------------------------------------------------------ pins

_NAME = re.compile(r"^([A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)\s*(?:\[[^\]]*\])?\s*(.*)$")
_URLISH = re.compile(r"^(?:git\+|https?:|file:|\.{1,2}[/\\]|[/\\]|[A-Za-z]:[/\\]|~)")
_EGG = re.compile(r"[#&]egg=([A-Za-z0-9._-]+)")
_SHA = re.compile(r"^[0-9a-fA-F]{40}$")
_TRAILING_VERSION = re.compile(r"(\d+(?:\.\d+)+)\s*$")
_EXACT = re.compile(r"^===?\s*([\w.+!-]+)$")


def _git_ref(url: str) -> str:
    """The ``@ref`` of ``git+https://host/org/repo@ref#subdirectory=...`` (``""`` when absent)."""
    rest = url.split("#", 1)[0]
    if "://" in rest:
        rest = rest.split("://", 1)[1]
        rest = rest.split("/", 1)[1] if "/" in rest else ""
    return rest.rsplit("@", 1)[1] if "@" in rest else ""


def _ref_pin(ref: str, label: str | None = None) -> tuple[str, str, str]:
    """``(kind, spec, version)`` of a git pin; ``label`` overrides the tag/commit guess."""
    if not ref:
        return "git", "git (default branch)", ""
    label = label or ("commit" if _SHA.match(ref) else "tag")
    found = _TRAILING_VERSION.search(ref) if label == "tag" else None
    return (
        "git",
        f"git {label} {ref[:12] if label == 'commit' else ref}",
        found.group(1) if found else "",
    )


def _target_pin(url: str, editable: bool) -> tuple[str, str, str]:
    if url.startswith("git+"):
        return _ref_pin(_git_ref(url))
    if url.startswith(("http:", "https:")):
        return "url", f"url {url}", ""
    kind = "editable" if editable else "path"
    return kind, f"{kind} {url.removeprefix('file://')}", ""


def parse_requirement(line: str, base: Path | None = None) -> dict | None:
    """One PEP 508-ish line as ``{package, kind, spec, version}`` or ``None``.

    ``kind`` is ``version`` / ``git`` / ``path`` / ``editable`` / ``url``; ``spec`` is a short
    display text; ``version`` is the exact version it pins when that can be told (``==x``, a git
    tag ending in a version), else ``""``. ``base`` resolves a ``-e ./dir`` to its project name.
    """
    line = re.split(r"\s#", line.strip(), maxsplit=1)[0].strip()
    if not line or line.startswith("#"):
        return None
    editable = False
    for flag in ("--editable=", "--editable ", "-e "):
        if line.startswith(flag):
            editable, line = True, line[len(flag) :].strip()
            break
    if line.startswith("-"):
        return None
    if _URLISH.match(line):
        url = line.split(";", 1)[0].strip()
        egg = _EGG.search(url)
        name = egg.group(1) if egg else _name_of_path(url, base)
        if not name:
            return None
        kind, spec, version = _target_pin(url, editable)
        return {"package": package_name(name), "kind": kind, "spec": spec, "version": version}
    line = line.split(";", 1)[0].strip()
    match = _NAME.match(line)
    if not match:
        return None
    name, rest = match.group(1), match.group(2).strip()
    if rest.startswith("@"):
        kind, spec, version = _target_pin(rest[1:].strip(), editable)
    else:
        spec = rest.replace(" ", "")
        exact = _EXACT.match(spec)
        kind, version = "version", exact.group(1) if exact else ""
        spec = spec or "(any)"
    return {"package": package_name(name), "kind": kind, "spec": spec, "version": version}


def _name_of_path(url: str, base: Path | None) -> str:
    target = url.split("#", 1)[0].removeprefix("file://")
    if base is not None:
        try:
            data = tomllib.loads((base / target / "pyproject.toml").read_text(encoding="utf-8"))
            if data.get("project", {}).get("name"):
                return str(data["project"]["name"])
        except (OSError, ValueError):
            pass
    return re.split(r"[/\\]", target.rstrip("/\\"))[-1] if target not in ("", ".") else ""


def _rel(root: Path, path: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def _pin(item: dict, root: Path, path: Path, line: int) -> dict:
    return {**item, "file": _rel(root, path), "line": line}


def _read_text(path: Path) -> str:
    """Text of a requirements file: UTF-8 or the UTF-16 that PowerShell redirection writes."""
    raw = path.read_bytes()
    if raw[:2] in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE):
        return raw.decode("utf-16", errors="replace")
    return raw.decode("utf-8-sig", errors="replace")


def _requirements_pins(root: Path, path: Path, depth: int = 0, seen: set | None = None) -> list:
    seen = set() if seen is None else seen
    if path in seen:
        return []
    seen.add(path)
    try:
        lines = _read_text(path).splitlines()
    except OSError:
        return []
    pins = []
    for number, text in enumerate(lines, 1):
        include = re.match(r"^\s*(?:-r|--requirement)[\s=]+(\S+)", text)
        if include:
            if depth == 0:
                pins += _requirements_pins(root, path.parent / include.group(1), 1, seen)
            continue
        item = parse_requirement(text, path.parent)
        if item:
            pins.append(_pin(item, root, path, number))
    return pins


def _line_of(lines: list[str], needle: str, start: int = 0) -> int:
    return next((i + 1 for i in range(start, len(lines)) if needle in lines[i]), 0)


def _pyproject_pins(root: Path, path: Path) -> list:
    try:
        text = path.read_text(encoding="utf-8-sig")
        data = tomllib.loads(text)
    except (OSError, ValueError):
        return []
    lines = text.splitlines()
    specs = list(data.get("project", {}).get("dependencies") or [])
    for group in (data.get("project", {}).get("optional-dependencies") or {}).values():
        specs += list(group or [])
    for group in (data.get("dependency-groups") or {}).values():
        specs += [s for s in group or [] if isinstance(s, str)]
    pins = []
    for spec in specs:
        item = parse_requirement(spec, path.parent) if isinstance(spec, str) else None
        if item:
            pins.append(_pin(item, root, path, _line_of(lines, spec)))
    uv = data.get("tool", {}).get("uv", {}).get("sources") or {}
    header = _line_of(lines, "[tool.uv.sources]")
    for name, source in uv.items():
        if not isinstance(source, dict):
            continue
        if "git" in source:
            ref = source.get("tag") or source.get("rev") or source.get("branch") or ""
            label = "tag" if source.get("tag") else "commit" if source.get("rev") else "branch"
            kind, spec, version = _ref_pin(ref, label)
        elif "path" in source:
            kind = "editable" if source.get("editable") else "path"
            spec, version = f"{kind} {source['path']}", ""
        else:
            continue
        item = {"package": package_name(name), "kind": kind, "spec": spec, "version": version}
        pins.append(_pin(item, root, path, _line_of(lines, name, header)))
    return pins


def _is_requirements(rel: str) -> bool:
    parts = rel.split("/")
    return rel.endswith(".txt") and (
        parts[-1].startswith("requirements") or (len(parts) > 1 and parts[-2] == "requirements")
    )


def collect_pins(root: Path, files: list[str]) -> list[dict]:
    """Every pin of every package in the project's requirement files and pyproject files."""
    pins, seen = [], set()
    for rel in files:
        path = root / rel
        if _is_requirements(rel):
            pins += _requirements_pins(root, path, 0, seen)
        elif rel.rsplit("/", 1)[-1] == "pyproject.toml":
            pins += _pyproject_pins(root, path)
    return pins


# ------------------------------------------------------------------ installed


def _site_dirs(root: Path) -> list[Path]:
    found = []
    for folder in VENV_FOLDERS:
        base = root / folder
        found += [base / "Lib" / "site-packages", *base.glob("lib*/python*/site-packages")]
    return [d for d in found if d.is_dir()]


def _import_names(info: Path) -> list[str]:
    try:
        text = (info / "top_level.txt").read_text(encoding="utf-8")
        return [n.strip() for n in text.splitlines() if n.strip()]
    except OSError:
        pass
    names = set()
    try:
        record = (info / "RECORD").read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    for row in record:
        head = row.split(",", 1)[0].replace("\\", "/")
        top = head.split("/", 1)[0]
        if top.startswith((".", "__")) or top.endswith((".dist-info", ".pth", ".data")):
            continue
        names.add(top[:-3] if top.endswith(".py") else top)
    return sorted(names)


def installed(root: Path, wanted: set[str]) -> dict[str, dict]:
    """``{package: {version, editable, commit, names}}`` of the wanted packages in the venv."""
    found: dict[str, dict] = {}
    for site in _site_dirs(root):
        try:
            entries = [p for p in site.iterdir() if p.name.endswith(".dist-info")]
        except OSError:
            continue
        for info in entries:
            package = package_name(info.name[: -len(".dist-info")].split("-", 1)[0])
            if package not in wanted or package in found:
                continue
            entry = {"version": "", "editable": False, "commit": "", "names": _import_names(info)}
            try:
                for row in (info / "METADATA").read_text(encoding="utf-8").splitlines():
                    if not row.strip():
                        break
                    if row.startswith("Version:"):
                        entry["version"] = row.split(":", 1)[1].strip()
                        break
            except OSError:
                pass
            try:
                direct = json.loads((info / "direct_url.json").read_text(encoding="utf-8"))
                entry["editable"] = bool((direct.get("dir_info") or {}).get("editable"))
                entry["commit"] = str((direct.get("vcs_info") or {}).get("commit_id") or "")
            except (OSError, ValueError, AttributeError):
                pass
            found[package] = entry
    return found


# ------------------------------------------------------------------ usages


def project_files(root: Path) -> list[str]:
    """Tracked files (relative, forward slashes); a bounded walk when git cannot list them."""
    out = git(root, "ls-files", "-z")
    if out:
        return [p for p in out.split("\0") if p]
    files: list[str] = []
    for base, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        files += [_rel(root, Path(base) / n) for n in names]
        if len(files) >= MAX_WALKED:
            break
    return files[:MAX_WALKED]


# Comments do not count as usage: "built on ui_kit/" in a header is not a static path. Quoted
# strings are matched first and kept, so `accept="image/*"` or `'a // b'` never opens a fake
# comment. A `//` comment needs line start or whitespace before it (URLs, `url(//cdn/x)`); CSS has
# block comments only.
# Python keeps inline `#` (it may sit inside a string).
_STRING = r"""("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')"""
_TEMPLATE = r"""("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`)"""
_BLOCK = r"/\*.*?\*/"
_MARKUP = r"<!--.*?-->|\{#.*?#\}|\{%\s*comment\s*%\}.*?\{%\s*endcomment\s*%\}"
_FLAGS = re.S | re.M
_SCRIPT_COMMENT = re.compile(_TEMPLATE + "|" + JS_COMMENT.pattern, _FLAGS)  # `/* */` and `//`
_CSS_COMMENT = re.compile(_STRING + "|" + _BLOCK, _FLAGS)
# Markup is tokenized: a comment, a tag (its quoted attribute values are kept whole, so a `<!--` or
# `/*` inside one opens nothing), or the content of <script>/<style>, which is stripped like JS/CSS.
# Text between tags is never a string, so a stray apostrophe there hides nothing. As in browsers,
# <script>/<style> ends at the first closing tag, even in a JS string (code writes `<\/script>`).
_ATTRS = r"""(?:"[^"]*"|'[^']*'|[^>"'])*"""
_MARKUP_TOKEN = re.compile(
    rf"(?P<comment>{_MARKUP})"
    rf"|(?P<open><(?P<name>script|style)\b{_ATTRS}>)(?P<body>.*?)(?P<close></(?P=name)\s*>)"
    rf"|(?P<tag></?[A-Za-z]{_ATTRS}>)",
    re.S | re.I,
)
_PY_COMMENT = re.compile(r"(?m)^[ \t]*#[^\n]*")
_COMMENT_BY_SUFFIX = {
    **dict.fromkeys(".js .mjs .ts .scss".split(), _SCRIPT_COMMENT),
    ".css": _CSS_COMMENT,
}
_MARKUP_SUFFIXES = frozenset(".html .htm .jinja .jinja2 .j2 .tpl .vue".split())


def _strip_markup(text: str) -> str:
    def repl(m: re.Match) -> str:
        if m.group("comment") is not None:
            return ""
        if m.group("open") is None:
            return m.group(0)
        inner = _CSS_COMMENT if m.group("name").lower() == "style" else _SCRIPT_COMMENT
        body = inner.sub(lambda b: b.group(1) or "", m.group("body"))
        return m.group("open") + body + m.group("close")

    return _MARKUP_TOKEN.sub(repl, text)


# A file copied or ported from a shared package says so in a comment, so that the copy is listed
# with the package's consumers and its base version can be compared with the latest. Marks are
# case-insensitive; the optional source path is never a comment closer. Form:
#   <ported|copied>-from: <package> <path in the package> @<version>
_COPY_MARK = re.compile(
    r"(?i)\b(?:ported|copied)-from:[ \t]*([A-Za-z0-9][A-Za-z0-9._-]*)"
    r"(?:[ \t]+(?!\*/|-->|#\}|%\}|\}\})([^\s@]+))?(?:[ \t]*@[ \t]*v?(\d+(?:\.\d+)*))?"
)


def strip_comments(text: str, suffix: str) -> str:
    """``text`` without its comments, for the given file suffix (unknown suffix: unchanged)."""
    if suffix == ".py":
        return _PY_COMMENT.sub("", text)
    if suffix in _MARKUP_SUFFIXES:
        return _strip_markup(text)
    pattern = _COMMENT_BY_SUFFIX.get(suffix)
    if pattern is None:
        return text
    return pattern.sub(lambda m: m.group(1) or "", text)


def copy_marks(text: str) -> list[dict]:
    """``ported-from``/``copied-from`` marks: ``{package, from, version}`` (``""`` if absent)."""
    return [
        {"package": package_name(m.group(1)), "from": m.group(2) or "", "version": m.group(3) or ""}
        for m in _COPY_MARK.finditer(text)
    ]


def _usage_patterns(names: list[str]) -> tuple[re.Pattern, re.Pattern, re.Pattern]:
    group = "|".join(re.escape(n) for n in sorted(set(names), key=len, reverse=True))
    imports = re.compile(rf"\b(?:import|from)\s+(?:{group})\b")
    quoted = re.compile(rf"""["'](?:{group})(?=["'.])""")
    static = re.compile(rf"(?<![\w.-])(?:{group})/")
    return imports, quoted, static


def usages(root: Path, files: list[str], wanted: dict[str, list[str]], skip: dict) -> dict:
    """``{package: {files, matches, top, copies}}`` in one pass over the project's text files.

    ``wanted`` maps a package to its import names; ``skip`` maps a package to a directory prefix
    (relative) whose files do not count, the package's own source. Comments are not usages; a
    ``ported-from`` mark in one makes the file a *copy* of the package instead.
    """
    patterns = {pkg: _usage_patterns(names) for pkg, names in wanted.items() if names}
    hits: dict[str, list[tuple[str, int]]] = {pkg: [] for pkg in patterns}
    copies: dict[str, list[dict]] = {pkg: [] for pkg in patterns}

    def skipped(pkg: str, rel: str) -> bool:
        prefix = skip.get(pkg)
        return prefix is not None and (not prefix or rel.startswith(prefix))

    for rel in files:
        suffix = Path(rel).suffix.lower()
        if suffix not in TEXT_SUFFIXES or rel.rsplit("/", 1)[-1].startswith("requirements"):
            continue
        path = root / rel
        try:
            if path.stat().st_size > MAX_BYTES:
                continue
            text = path.read_bytes().decode("utf-8", errors="ignore")
        except OSError:
            continue
        if "-from:" in text.lower():
            for mark in copy_marks(text):
                if mark["package"] in copies and not skipped(mark["package"], rel):
                    copies[mark["package"]].append({"path": rel, **mark})
        code = None  # the text without comments, computed once and only when a name occurs
        for pkg, (imports, quoted, static) in patterns.items():
            if skipped(pkg, rel) or not any(n in text for n in wanted[pkg]):
                continue
            if code is None:
                code = strip_comments(text, suffix)
            if suffix == ".py":
                count = len(imports.findall(code))
                if "INSTALLED_APPS" in code:  # a quoted name in a .py file is a Django app entry
                    count += len(quoted.findall(code))
            else:
                count = len(static.findall(code)) + len(quoted.findall(code))
            if count:
                hits[pkg].append((rel, count))
    result = {}
    for pkg, items in hits.items():
        items.sort(key=lambda item: (-item[1], item[0]))
        result[pkg] = {
            "files": len(items),
            "matches": sum(c for _, c in items),
            "top": [{"path": p, "count": c} for p, c in items[:MAX_LISTED]],
            "copies": copies[pkg],
        }
    return result


def copy_status(version: str, latest: str) -> str:
    """``current``, ``behind``, ``ahead`` or ``unknown`` for a copy made from ``version``."""
    have, last = _version_key(version), _version_key(latest)
    if have is None or last is None:
        return "unknown"
    return "current" if have == last else "behind" if have < last else "ahead"


# ------------------------------------------------------------------ sources, tests


def test_command(root: Path) -> tuple[str, bool]:
    """``(command, guessed)``: the declared ``test`` or a guess; ``("", False)`` when unknown."""
    try:
        declared = config_module.load(root).test
    except (OSError, ValueError):
        declared = ""
    if declared:
        return declared, False
    try:
        pyproject = (root / "pyproject.toml").read_text(encoding="utf-8", errors="ignore")
    except OSError:
        pyproject = ""
    if (
        (root / "pytest.ini").is_file()
        or "[tool.pytest" in pyproject
        or (root / "conftest.py").is_file()
        or (root / "tests" / "conftest.py").is_file()
    ):
        return "pytest", True
    if (root / "manage.py").is_file():
        return "python manage.py test", True
    return "", False


def sources_in(root: Path, files: list[str], project: str) -> dict[str, dict]:
    """Packages whose source is in this project: ``{package: {version, dir, project, root}}``."""
    found: dict[str, dict] = {}
    for rel in files:
        if rel.rsplit("/", 1)[-1] != "pyproject.toml":
            continue
        try:
            meta = tomllib.loads((root / rel).read_text(encoding="utf-8-sig")).get("project") or {}
        except (OSError, ValueError):
            continue
        if not isinstance(meta.get("name"), str):
            continue
        folder = rel.rsplit("/", 1)[0] if "/" in rel else ""
        found.setdefault(
            package_name(meta["name"]),
            {
                "version": str(meta.get("version") or ""),
                "dir": folder,
                "project": project,
                "root": str(root),
            },
        )
    return found


# Folders with an __init__.py that are not the importable package (a `tests` package would match
# every project's own `from tests import ...`).
NOT_PACKAGES = {"tests", "test", "testing", "docs", "examples", "example", "scripts", "benchmarks"}


def _source_names(root: Path, folder: str, files: list[str]) -> list[str]:
    """Import names of a package from its source tree: top folders holding ``__init__.py``."""
    names = set()
    for rel in files:
        parts = rel.split("/")
        base = folder.split("/") if folder else []
        if parts[: len(base)] != base or parts[-1] != "__init__.py":
            continue
        inner = parts[len(base) :]
        if inner[0] == "src":
            inner = inner[1:]
        if len(inner) == 2 and inner[0] not in NOT_PACKAGES:  # <name>/__init__.py
            names.add(inner[0])
    return sorted(names)


# ------------------------------------------------------------------ drift


def _version_key(text: str) -> tuple[int, ...] | None:
    match = re.match(r"v?(\d+(?:\.\d+)*)", text.strip())
    if not match:
        return None
    parts = [int(p) for p in match.group(1).split(".")]
    return tuple(parts + [0] * (4 - len(parts)))


def drift_label(pins: list[dict], inst: dict | None, latest: str) -> tuple[str, str]:
    """``(label, status)``: where the project stands against the latest known version."""
    parts = []
    if pins:
        parts.append("pinned " + ", ".join(dict.fromkeys(p["spec"] for p in pins)))
    else:
        parts.append("not pinned")
    if inst:
        text = inst["version"] or "?"
        if inst["editable"]:
            text += " editable"
        elif inst["commit"]:
            text += f" @{inst['commit'][:8]}"
        parts.append(f"installed {text}")
    if latest:
        parts.append(f"latest {latest}")
    current = (inst or {}).get("version") or next((p["version"] for p in pins if p["version"]), "")
    if not latest:
        status = "latest unknown"
    elif inst and inst["editable"]:
        status = "editable"
    elif not current or _version_key(current) is None or _version_key(latest) is None:
        status = "unknown"
    else:
        a, b = _version_key(current), _version_key(latest)
        status = "behind" if a < b else "current" if a == b else "ahead"
    return f"{', '.join(parts)} -> {status}", status


# ------------------------------------------------------------------ manual entries


def load_manual(file: Path | None = None) -> tuple[list[dict], list[str]]:
    """Entries of ``~/.pbrain/consumers.toml`` and notes; a bad file is ignored, never fatal."""
    file = file or registry.home() / MANUAL_FILE
    if not file.is_file():
        return [], []
    try:
        data = tomllib.loads(file.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        return [], [f"{file}: ignored ({error})"]
    entries = []
    for item in data.get("consumer") or []:
        if isinstance(item, dict) and item.get("package") and item.get("name"):
            entries.append(
                {
                    "package": package_name(str(item["package"])),
                    "name": str(item["name"]),
                    "where": str(item.get("where") or ""),
                    "test": str(item.get("test") or ""),
                }
            )
    return entries, []


# ------------------------------------------------------------------ scan


def registered_projects() -> list[dict]:
    """Registered projects with a ``pbrain.toml``: ``{root, name, files}`` (files listed once)."""
    projects = []
    for entry in registry.load():
        if not registry.has_config(entry["root"]):
            continue
        root = Path(entry["root"])
        projects.append(
            {"root": root, "name": entry.get("name") or root.name, "files": project_files(root)}
        )
    return projects


def find_sources(projects: list[dict]) -> dict[str, dict]:
    found: dict[str, dict] = {}
    for project in projects:
        for pkg, src in sources_in(project["root"], project["files"], project["name"]).items():
            found.setdefault(pkg, src)
    return found


def scan(wanted, projects: list[dict], sources: dict[str, dict], manual: list[dict]) -> list[dict]:
    """One report per wanted package: latest version, source, consumers, manual entries."""
    wanted = {package_name(w) for w in wanted}
    per_project = []
    names: dict[str, set] = {}
    for pkg in wanted:
        src = sources.get(pkg)
        base = [pkg.replace("-", "_")]
        derived = []
        if src:
            for project in projects:
                if str(project["root"]) == src["root"]:
                    derived = _source_names(project["root"], src["dir"], project["files"])
        names[pkg] = set(derived or base)
    for project in projects:
        pins = [
            p for p in collect_pins(project["root"], project["files"]) if p["package"] in wanted
        ]
        inst = installed(project["root"], wanted)
        for pkg, entry in inst.items():
            names[pkg].update(entry["names"])
        per_project.append((project, pins, inst))
    reports = {
        pkg: {
            "package": pkg,
            "latest": (sources.get(pkg) or {}).get("version", ""),
            "source": sources.get(pkg),
            "consumers": [],
            "manual": [m for m in manual if m["package"] == pkg],
        }
        for pkg in sorted(wanted)
    }
    for project, pins, inst in per_project:
        root = project["root"]
        skip = {
            pkg: (src["dir"] + "/" if src["dir"] else "")
            for pkg in wanted
            if (src := sources.get(pkg)) and src["root"] == str(root)
        }
        found = usages(root, project["files"], {p: sorted(n) for p, n in names.items()}, skip)
        command, guessed = None, False
        for pkg, report in reports.items():
            mine = [p for p in pins if p["package"] == pkg]
            use = found.get(pkg) or {"files": 0, "matches": 0, "top": [], "copies": []}
            for copy in use["copies"]:
                copy["status"] = copy_status(copy["version"], report["latest"])
            own = pkg in skip
            if not (mine or use["files"] or use["copies"] or (pkg in inst and not own)):
                continue
            if command is None:
                command, guessed = test_command(root)
            label, status = drift_label(mine, inst.get(pkg), report["latest"])
            report["consumers"].append(
                {
                    "project": project["name"],
                    "root": str(root),
                    "pins": [
                        {
                            "spec": p["spec"],
                            "where": f"{p['file']}:{p['line']}" if p["line"] else p["file"],
                        }
                        for p in mine
                    ],
                    "installed": inst.get(pkg),
                    "drift": label,
                    "status": status,
                    "usage": use,
                    "test": command,
                    "test_guessed": guessed,
                }
            )
    return list(reports.values())


def collect(config, names: list[str]) -> dict:
    """The report of ``pbrain consumers``: ``{mode, packages, notes}``."""
    projects = registered_projects()
    sources = find_sources(projects)
    manual, notes = load_manual()
    mode = "named"
    if names:
        wanted = [package_name(n) for n in names]
    else:
        here = str(registry.normalize(config.root))
        wanted = [p for p, s in sources.items() if s["root"] == here]
        mode = "own"
        if not wanted:
            mode = "all"
            wanted = sorted(set(sources) | {m["package"] for m in manual})
    packages = scan(wanted, projects, sources, manual) if wanted else []
    if mode == "all":
        packages = [p for p in packages if p["consumers"] or p["manual"]]
    return {"mode": mode, "packages": packages, "notes": notes}


# ------------------------------------------------------------------ check hook


def _is_source_change(rel: str) -> bool:
    top = rel.split("/", 1)[0]
    return not (top in {"docs", "tests", "test", ".github", ".pbrain"} or rel.endswith(".md"))


def check_warnings(config, paths: list[str]) -> list[str]:
    """One warning per package of this repo whose files changed and that other projects use."""
    if not paths or not registry.load():
        return []
    own_files = project_files(config.root)
    own = sources_in(config.root, own_files, config.project)
    prefixes = {pkg: src["dir"] + "/" if src["dir"] else "" for pkg, src in own.items()}
    changed = []
    for path in paths:
        if not _is_source_change(path):
            continue
        # a file belongs to the innermost package directory holding it, not also to the repo root's
        owners = [pkg for pkg, prefix in prefixes.items() if path.startswith(prefix)]
        if owners:
            pkg = max(owners, key=lambda name: len(prefixes[name]))
            if pkg not in changed:
                changed.append(pkg)
    if not changed:
        return []
    projects = registered_projects()
    sources = {**find_sources(projects), **own}
    manual, _ = load_manual()
    warnings = []
    for report in scan(changed, projects, sources, manual):
        users = [c for c in report["consumers"] if c["root"] != str(config.root.resolve())]
        if not users and not report["manual"]:
            continue
        parts = []
        for user in users[:MAX_NAMES]:
            pin = "pinned " + user["pins"][0]["spec"] if user["pins"] else "no pin"
            inst = user["installed"]
            have = "installed " + (inst["version"] or "?") if inst else "not installed"
            copied = user["usage"]["copies"]
            if copied:
                behind = sum(c["status"] == "behind" for c in copied)
                have += f", {len(copied)} copied file(s)" + (f", {behind} behind" if behind else "")
            parts.append(f"{user['project']} ({pin}, {have})")
        text = ", ".join(parts)
        if len(users) > MAX_NAMES:
            text += f", +{len(users) - MAX_NAMES} more"
        if report["manual"]:
            text += f"; +{len(report['manual'])} manual"
        warnings.append(
            f"consumers: {report['package']} changed; used by {len(users)} project(s): {text}; "
            f"run `pbrain consumers {report['package']}`"
        )
    return warnings


# ------------------------------------------------------------------ command


def _format_package(report: dict) -> list[str]:
    source = report["source"]
    head = f"{report['package']}  latest {report['latest'] or 'unknown'}"
    if source:
        where = source["dir"] or "."
        head += f"  (source: {source['project']} {where})"
    lines = [head]
    for user in report["consumers"]:
        lines.append(f"  {user['project']}")
        for pin in user["pins"]:
            lines.append(f"    pin:       {pin['spec']}  ({pin['where']})")
        if not user["pins"]:
            lines.append("    pin:       none")
        inst = user["installed"]
        if inst:
            extra = (
                " (editable)"
                if inst["editable"]
                else f" (@{inst['commit'][:8]})"
                if inst["commit"]
                else ""
            )
            lines.append(f"    installed: {inst['version'] or '?'}{extra}")
        lines.append(f"    drift:     {user['drift']}")
        use = user["usage"]
        if use["files"]:
            top = ", ".join(f"{t['path']} ({t['count']})" for t in use["top"][:3])
            lines.append(f"    usage:     {use['files']} file(s): {top}")
        elif not use["copies"]:
            lines.append("    usage:     none found")
        for copy in use["copies"]:
            base = f" <- {copy['from']}" if copy["from"] else ""
            ver = f" @{copy['version']}" if copy["version"] else " (no version)"
            lines.append(f"    copy:      {copy['path']}{base}{ver} -> {copy['status']}")
        test = user["test"] and f"{user['test']}{' (guessed)' if user['test_guessed'] else ''}"
        lines.append(f"    test:      {test or 'unknown'}")
    for item in report["manual"]:
        lines.append(f"  {item['name']}  [manual] {item['where']}".rstrip())
        if item["test"]:
            lines.append(f"    test:      {item['test']}")
    if not report["consumers"] and not report["manual"]:
        lines.append("  no consumer found")
    return lines


def _command(args, config) -> int:
    result = collect(config, args.packages)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    for note in result["notes"]:
        print(f"pbrain consumers: {note}", file=sys.stderr)
    packages = result["packages"]
    if not packages:
        print(
            "No shared package with consumers found (`pbrain projects`, ~/.pbrain/consumers.toml)."
        )
        return 0
    if result["mode"] == "all":
        for report in packages:
            names = [c["project"] for c in report["consumers"]] + [
                m["name"] for m in report["manual"]
            ]
            print(
                f"{report['package']}  latest {report['latest'] or 'unknown'}  "
                f"{len(names)} consumer(s): {', '.join(names)}"
            )
        return 0
    for report in packages:
        print("\n".join(_format_package(report)))
    return 0


def add_parser(subparsers) -> None:
    parser = subparsers.add_parser(
        "consumers",
        help="Which registered projects use a shared package, at which version, and how to test.",
    )
    parser.add_argument(
        "packages",
        nargs="*",
        metavar="PACKAGE",
        help="Package names (default: those published by this project, else every shared one).",
    )
    parser.add_argument("--json", action="store_true", help="Machine-readable output.")
    parser.set_defaults(func=_command)
