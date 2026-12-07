"""Slim the agent rule files (CLAUDE.md, AGENTS.md, GEMINI.md) without losing what moves out.

Rule files are loaded whole into every agent session, so specs and wiki-like knowledge pasted into
them cost tokens on every small task. This module is the deterministic part of that track (the
reading is done by subagents, see ``pbrain onboard guide``):

- ``rule_files``  size of every rule file (own text plus ``@path`` imports) and its sections.
- ``batches``     one onboarding batch per rule file over the ``[rules].max_tokens`` budget.
- ``apply``       move the sections the subagents classified out of the rule file and leave a
  generated "Read when relevant" block of links (with when-to-read triggers) behind. An agent that
  never runs pbrain still finds the moved knowledge by following those links.
- ``check``       used by ``pbrain check``: broken links in the moved block, rule files over budget.

No LLM here; every step is exact and repeatable.
"""

from __future__ import annotations

import difflib
import hashlib
import os
import re
import shutil
from pathlib import Path
from urllib.parse import quote as url_quote
from urllib.parse import unquote

from . import onboard
from .init import MARK_END, MARK_START
from .onboard import ONBOARD_DIR, RULE_FILES, _flat, _tokens
from .packs import END as PACKS_END
from .packs import START as PACKS_START

MOVED_START = "<!-- pbrain:moved:start -->"
MOVED_END = "<!-- pbrain:moved:end -->"
MOVE_ACTIONS = ("wiki", "spec", "nested", "procedure", "link")
ACTIONS = ("keep", *MOVE_ACTIONS, "drop")
# Fields a rules candidate needs besides the always-required ones, by action.
ACTION_FIELDS = {
    "keep": (),
    "wiki": ("when", "title", "topic", "kind", "claim"),
    "spec": ("when", "title", "target"),
    "nested": ("when", "title", "target"),
    "procedure": ("when", "title", "target"),
    "link": ("when", "title", "target"),
    "drop": (),
}
DUP_MIN_LINES = 3  # sections with fewer content lines are never flagged as duplicates
DUP_MIN_FRACTION = 0.8
BULLET = re.compile(r"^(?:[\s>*+\-]+|\d+[.)]\s+)")
HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+\S")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
IMPORT = re.compile(r"(?<![\w@/.\\-])@([\w.~/\\-][^\s`'\"<>()\[\]]*)")
CODE_SPAN = re.compile(r"`[^`]*`")
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
ENTRY = re.compile(r"^- (.*?): \[(.*)\]\((.*)\)\s*$")


# ---------------------------------------------------------------------------------------------
# reading rule files


def _read_normalized(path: Path) -> tuple[str, str]:
    """``(text with \\n line ends, original line ending)``."""
    raw = path.read_bytes().decode("utf-8", errors="replace")
    eol = "\r\n" if "\r\n" in raw else "\n"
    return raw.replace("\r\n", "\n"), eol


def _lines(text: str) -> list[str]:
    parts = text.split("\n")
    if parts and parts[-1] == "":
        parts.pop()
    return parts


def _join(lines: list[str]) -> str:
    return "\n".join(lines) + "\n" if lines else ""


def _digest(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def _scan(lines: list[str]) -> list[str]:
    """Kind of each line: ``text``, ``code`` (fenced) or a ``managed``/``packs``/``moved`` block."""
    kinds, state, fence = [], "text", ""
    for line in lines:
        stripped = line.strip()
        if state == "text":
            if stripped == MARK_START:
                state = "managed"
            elif stripped == PACKS_START:
                state = "packs"
            elif stripped == MOVED_START:
                state = "moved"
            elif (match := FENCE.match(line)) is not None:
                state, fence = "code", match.group(1)
        elif state == "code":
            if stripped and set(stripped) == {fence[0]} and len(stripped) >= len(fence):
                kinds.append("code")
                state = "text"
                continue
        elif (state, stripped) in (
            ("managed", MARK_END),
            ("packs", PACKS_END),
            ("moved", MOVED_END),
        ):
            kinds.append(state)
            state = "text"
            continue
        kinds.append(state)
    return kinds


def split_sections(path: str, lines: list[str]) -> list[dict]:
    """Sections of one file, split at every heading; blocks owned by pbrain are left out."""
    kinds = _scan(lines)
    found: list[dict] = []
    current: tuple[int, str] | None = None

    def close(end: int) -> None:
        if current is None or not any(line.strip() for line in lines[current[0] : end + 1]):
            return
        start = current[0]
        size = sum(len(line) + 1 for line in lines[start : end + 1])
        found.append(
            {
                "id": f"{path}#L{start + 1}",
                "heading": current[1],
                "start": start + 1,
                "end": end + 1,
                "tokens": _tokens(size),
            }
        )

    for i, line in enumerate(lines):
        if kinds[i] in ("managed", "packs", "moved"):
            close(i - 1)
            current = None
        elif kinds[i] == "text" and HEADING.match(line):
            close(i - 1)
            current = (i, re.sub(r"^\s*#+\s*|\s*#+\s*$", "", line).strip())
        elif current is None:
            current = (i, "")
    close(len(lines) - 1)
    return found


def _imports(root: Path, rel: str, lines: list[str]) -> list[str]:
    """Files pulled in with ``@path`` (own line or whole word), as posix paths from the root."""
    base = (root / rel).parent
    top = root.resolve()
    found: list[str] = []
    for line, kind in zip(lines, _scan(lines), strict=True):
        if kind != "text":
            continue
        for match in IMPORT.finditer(CODE_SPAN.sub("", line)):
            name = match.group(1).rstrip(".,;:!?")
            if not name or name.startswith("~") or "://" in name:
                continue
            target = (base / name.replace("\\", "/")).resolve()
            if not (target.is_file() and target.is_relative_to(top)):
                continue
            path = target.relative_to(top).as_posix()
            if path != rel and path not in found:
                found.append(path)
    return found


def rule_files(config) -> list[dict]:
    """Every CLAUDE.md / AGENTS.md / GEMINI.md of the project with sizes, imports and sections."""
    root = config.root
    wiki = config.wiki_dir.relative_to(root).as_posix().rstrip("/") + "/"
    out = []
    for rel in onboard._files(root):
        if rel.startswith(wiki) or rel.rsplit("/", 1)[-1] not in RULE_FILES:
            continue
        try:
            text, _ = _read_normalized(root / rel)
        except OSError:
            continue
        lines = _lines(text)
        imports = []
        for path in _imports(root, rel, lines):
            try:
                imports.append(
                    {"path": path, "tokens": _tokens(len(_read_normalized(root / path)[0]))}
                )
            except OSError:
                continue
        own = _tokens(len(text))
        out.append(
            {
                "path": rel,
                "tokens": own + sum(i["tokens"] for i in imports),
                "own_tokens": own,
                "hash": _digest(text),
                "imports": imports,
                "sections": split_sections(rel, lines),
            }
        )
    return out


def over_budget(config, files: list[dict] | None = None) -> list[dict]:
    limit = config.rules.max_tokens
    return [f for f in (rule_files(config) if files is None else files) if f["tokens"] > limit]


def budget_line(config, entry: dict) -> str:
    """One printable line: ``CLAUDE.md ~3,100 tok (budget 2,500): over``."""
    limit = config.rules.max_tokens
    state = "over" if entry["tokens"] > limit else "ok"
    more = f", {len(entry['imports'])} import(s)" if entry["imports"] else ""
    return f"{entry['path']} ~{entry['tokens']:,} tok (budget {limit:,}): {state}{more}"


def _norm_line(line: str) -> str:
    """A line for duplicate matching: bullets and spacing dropped, case folded; '' if no words."""
    text = " ".join(BULLET.sub("", line.strip()).casefold().split())
    return text if any(c.isalnum() for c in text) else ""


def _content_lines(lines: list[str]) -> list[str]:
    """Normalized non-blank lines of a section, without its own heading line."""
    if lines and HEADING.match(lines[0]):
        lines = lines[1:]
    return [n for n in map(_norm_line, lines) if n]


def _coverage(content: list[str], index: set[str]) -> float:
    return sum(1 for n in content if n in index) / len(content) if content else 0.0


def _mark_duplicates(config, sources: list[dict]) -> None:
    """Set ``duplicate_of`` ({path, percent}) on sections mostly copied from a repo document."""
    own = {s["path"] for s in sources}
    wanted: list[tuple[dict, list[str]]] = []
    for source in sources:
        lines = _lines(_read_normalized(config.root / source["path"])[0])
        for section in source["sections"]:
            content = _content_lines(lines[section["start"] - 1 : section["end"]])
            if len(content) >= DUP_MIN_LINES:
                wanted.append((section, content))
    if not wanted:
        return
    for item in onboard.sources(config):
        if item["kind"] != "doc" or item["path"] in own:
            continue
        try:
            index = {
                n
                for n in map(
                    _norm_line, _read_normalized(config.root / item["path"])[0].split("\n")
                )
                if n
            }
        except OSError:
            continue
        for section, content in wanted:
            fraction = _coverage(content, index)
            best = section.get("duplicate_of")
            if fraction >= DUP_MIN_FRACTION and (best is None or fraction * 100 > best["percent"]):
                section["duplicate_of"] = {"path": item["path"], "percent": int(fraction * 100)}


def link_problem(config, item: dict, batch: dict) -> str | None:
    """Error text when a ``link`` target does not exist or does not cover its section."""
    target = str(item.get("target") or "").replace("\\", "/").lstrip("/")
    path = _project_path(config.root, target) if target else None
    if path is None or not path.is_file():
        return f"link target does not exist: {target or '(empty)'}"
    if target in {s["path"] for s in batch["sources"]}:
        return f"link target is a source file of the batch: {target}"
    for source in batch["sources"]:
        for section in source["sections"]:
            if section["id"] == item["id"]:
                lines = _lines(_read_normalized(config.root / source["path"])[0])
                content = _content_lines(lines[section["start"] - 1 : section["end"]])
                index = {n for n in map(_norm_line, _read_normalized(path)[0].split("\n")) if n}
                if _coverage(content, index) < DUP_MIN_FRACTION:
                    return (
                        f"link target {target} does not hold at least "
                        f"{int(DUP_MIN_FRACTION * 100)}% of the section's lines"
                    )
                return None
    return None


def rule_batches(config, files: list[dict], first: int) -> list[dict]:
    """One ``rules`` batch per over-budget rule file; ids continue from number ``first``."""
    root, limit = config.root, config.rules.max_tokens
    result = []
    for entry in over_budget(config, files):
        sources = [
            {
                "path": entry["path"],
                "kind": "rules",
                "tokens": entry["own_tokens"],
                "hash": entry["hash"],
                "sections": entry["sections"],
            }
        ]
        for item in entry["imports"]:
            if item["tokens"] * 2 <= limit:
                continue
            text, _ = _read_normalized(root / item["path"])
            sources.append(
                {
                    "path": item["path"],
                    "kind": "rules",
                    "tokens": item["tokens"],
                    "hash": _digest(text),
                    "sections": split_sections(item["path"], _lines(text)),
                }
            )
        _mark_duplicates(config, sources)
        result.append(
            {
                "id": f"b{first + len(result):02d}",
                "kind": "rules",
                "tokens": sum(s["tokens"] for s in sources),
                "rule_file": entry["path"],
                "sources": sources,
            }
        )
    return result


def section_ids(batch: dict) -> list[str]:
    return [s["id"] for source in batch["sources"] for s in source.get("sections", ())]


def rules_sources_text(batch: dict) -> str:
    """The batch's sources and section ids for the brief."""
    out = []
    for source in batch["sources"]:
        out.append(f"- {source['path']} (~{source['tokens']:,} tokens)")
        for s in source["sections"]:
            heading = s["heading"] or "(text before the first heading)"
            dup = s.get("duplicate_of")
            note = f" — duplicate of {dup['path']} ({dup['percent']}% of lines)" if dup else ""
            out.append(f"  - `{s['id']}` lines {s['start']}-{s['end']}: {heading}{note}")
    return "\n".join(out)


# ---------------------------------------------------------------------------------------------
# applying the classification


def _moved_line(when: str, title: str, link: str) -> str:
    return f"- {when}: [{title}]({link})"


def _block(entries: list[str]) -> list[str]:
    return [
        MOVED_START,
        "## Read when relevant",
        "",
        "Moved out of this file to keep it short. Before the matching work, read the linked file.",
        "",
        *entries,
        MOVED_END,
    ]


def _with_block(lines: list[str], entries: list[tuple[str, str, str]]) -> list[str]:
    """``lines`` with the moved block holding its old entries plus ``entries``."""
    kinds = _scan(lines)
    moved = [i for i, k in enumerate(kinds) if k == "moved"]
    managed = [i for i, k in enumerate(kinds) if k == "managed"]
    known: dict[tuple[str, str], str] = {}
    extra: list[str] = []
    for i in moved:
        match = ENTRY.match(lines[i])
        if match:
            known.setdefault((match.group(1), match.group(3)), lines[i].rstrip())
        elif lines[i].startswith("- "):
            extra.append(lines[i].rstrip())
    for when, title, link in entries:
        known.setdefault((when, link), _moved_line(when, title, link))
    block = _block([*known.values(), *extra])
    if moved:
        return [*lines[: moved[0]], *block, *lines[moved[-1] + 1 :]]
    if managed:
        end = managed[-1] + 1
        rest = lines[end:]
        return [*lines[:end], "", *block, *(["", *rest] if rest and rest[0].strip() else rest)]
    body = list(lines)
    while body and not body[-1].strip():
        body.pop()
    return [*body, "", *block]


def _rel_link(root: Path, rule_file: str, target: str) -> str:
    folder = (root / rule_file).parent
    link = Path(os.path.relpath(root / target, folder)).as_posix()
    return url_quote(link, safe="/#._-~")


def _project_path(root: Path, rel: str) -> Path | None:
    path = (root / rel).resolve()
    return path if path.is_relative_to(root.resolve()) else None


def _plan_changes(config, approve_drop: set[str], approve: set[str] = frozenset()) -> dict:
    """Validate everything and compute new file contents; nothing is written here."""
    root = config.root
    result: dict = {"errors": [], "notes": [], "files": {}, "counts": {}, "over": []}
    errors, notes = result["errors"], result["notes"]
    current = onboard.load_plan(config)
    if not current:
        errors.append("no plan: run `pbrain onboard plan` first")
        return result
    rbatches = [b for b in current["batches"] if b["kind"] == "rules"]
    if not rbatches:
        errors.append("no rules batch in the plan: no rule file is over budget")
        return result

    originals: dict[str, tuple[list[str], str]] = {}  # existing files read: lines, eol
    removals: dict[str, set[int]] = {}
    targets: dict[str, list[tuple[str, str]]] = {}  # spec/nested/procedure: (quote, text) to add
    moved: dict[str, list[tuple[str, str, str]]] = {}
    counts = {"moved": 0, "dropped": 0, "kept": 0, "low": 0, "unapproved_drop": 0}

    def original(rel: str) -> list[str] | None:
        if rel not in originals:
            path = root / rel
            if not path.is_file():
                return None
            text, eol = _read_normalized(path)
            originals[rel] = (_lines(text), eol)
        return originals[rel][0]

    cache: dict = {}
    low_ids: dict[str, list[str]] = {}  # rule file -> low-confidence ids still kept
    known_ids = {i for b in rbatches for i in section_ids(b)}
    for sid in sorted(approve - known_ids):
        notes.append(f"{sid}: --approve id is not a section of the plan, ignored")
    for batch in rbatches:
        cfile = root / ONBOARD_DIR / "candidates" / f"{batch['id']}.jsonl"
        if not cfile.is_file():
            notes.append(f"{batch['id']}: no candidates yet, skipped")
            continue
        sections: dict[str, tuple[dict, dict]] = {}
        stale = False
        for source in batch["sources"]:
            lines = original(source["path"])
            if lines is None or _digest(_join(lines)) != source.get("hash"):
                errors.append(
                    f"{source['path']}: changed since the plan; run `pbrain onboard plan` again"
                )
                stale = True
                continue
            for s in source["sections"]:
                sections[s["id"]] = (source, s)
        if stale:
            continue
        good, found = onboard.verify_file(config, cfile, cache)
        if found:
            errors += [f"{e} (run `pbrain onboard verify`)" for e in found]
            continue
        rule_file = batch["rule_file"]
        for item in good:
            action, sid = item["action"], item["id"]
            source, section = sections[sid]
            if action == "keep":
                counts["kept"] += 1
                continue
            if action == "drop":
                if sid not in approve_drop:
                    counts["unapproved_drop"] += 1
                    notes.append(f"{sid}: drop proposed ({item['reason']}); kept until approved")
                    continue
                counts["dropped"] += 1
            elif item["confidence"] == "low" and sid not in approve and action != "link":
                # a `link` passed verify: the program checked that the target holds the section,
                # so the model's doubt adds nothing
                counts["low"] += 1
                low_ids.setdefault(rule_file, []).append(sid)
                notes.append(
                    f"{sid}: {action} with low confidence ({item['reason']}); "
                    f"kept until you decide (apply it with `--approve {sid}`)"
                )
                continue
            else:
                before = len(errors)
                link = _place(config, item, source, section, batch, original, targets, errors)
                if len(errors) != before:
                    continue
                moved.setdefault(rule_file, []).append((item["when"], item["title"], link))
                counts["moved"] += 1
            removals.setdefault(source["path"], set()).update(
                range(section["start"] - 1, section["end"])
            )
    result["counts"] = counts
    if errors:
        return result

    for rel, drop in removals.items():
        lines = [line for i, line in enumerate(originals[rel][0]) if i not in drop]
        if rel in moved:
            lines = _with_block(lines, moved[rel])
        result["files"][rel] = (originals[rel][0], lines, originals[rel][1], False)
    for rel, entries in moved.items():
        if (
            rel not in result["files"]
        ):  # moved from an import only: block still goes to the rule file
            lines = originals[rel][0] if rel in originals else original(rel) or []
            result["files"][rel] = (lines, _with_block(lines, entries), originals[rel][1], False)
    # A target may also be a source of another batch: add on top of what is left of it, never on
    # the original, so its removals and its "Read when relevant" block survive.
    for rel, additions in targets.items():
        old = original(rel)
        eol = originals[rel][1] if rel in originals else "\n"
        lines = result["files"][rel][1] if rel in result["files"] else list(old or [])
        for quote, text in additions:
            if f" {quote} " not in f" {_flat(_join(lines))} ":
                while lines and not lines[-1].strip():
                    lines = lines[:-1]
                lines = [*lines, *([""] if lines else []), *_lines(text + "\n")]
        result["files"][rel] = (old or [], lines, eol, old is None)
    result["over"] = _still_over(config, result["files"], low_ids)
    return result


def _still_over(config, files: dict, low_ids: dict[str, list[str]]) -> list[dict]:
    """Rule files over budget once the planned changes are applied."""
    limit = config.rules.max_tokens

    def size(rel: str, now: int) -> int:
        return _tokens(len(_join(files[rel][1]))) if rel in files else now

    out = []
    for entry in rule_files(config):
        total = size(entry["path"], entry["own_tokens"]) + sum(
            size(i["path"], i["tokens"]) for i in entry["imports"]
        )
        if total > limit:
            out.append(
                {"path": entry["path"], "tokens": total, "low": low_ids.get(entry["path"], [])}
            )
    return out


def _place(config, item, source, section, batch, original, targets, errors) -> str:
    """Make the target hold the section; return the link text for the rule file's block."""
    root = config.root
    action, sid = item["action"], item["id"]
    target = str(item.get("target") or "").replace("\\", "/").lstrip("/")
    rule_file = batch["rule_file"]
    lines = original(source["path"])
    text = _join(lines[section["start"] - 1 : section["end"]]).strip("\n")
    quote = _flat(item["quote"])
    if f" {quote} " not in f" {_flat(text)} ":
        errors.append(f"{sid}: quote is not in this section")
        return ""
    if not target or _project_path(root, target) is None:
        errors.append(f"{sid}: target missing or outside the project: {target or '(empty)'}")
        return ""
    if target in {s["path"] for s in batch["sources"]}:
        errors.append(f"{sid}: target is a source file of the batch: {target}")
        return ""
    if action == "link":  # nothing is written: the target already holds the text (verified)
        if original(target) is None:
            errors.append(f"{sid}: link target does not exist: {target}")
            return ""
        return _rel_link(root, rule_file, target)
    if action == "wiki":
        page = original(target)
        if page is None:
            errors.append(f"{sid}: target not written yet: {target}")
            return ""
        # The page may be written in another language than the rule file: naming the rule file
        # under `sources:` is the page's own trace back, as for any ingested document.
        from .wiki import parse_front_matter

        text_page = _join(page)
        listed = (parse_front_matter(text_page) or {}).get("sources") or []
        if isinstance(listed, str):
            listed = [listed]
        named = source["path"] in {str(s).replace("\\", "/") for s in listed}
        if not named and f" {quote} " not in f" {_flat(text_page)} ":
            errors.append(
                f"{sid}: target {target} neither quotes the section nor lists "
                f"{source['path']} under sources"
            )
            return ""
        return _rel_link(root, rule_file, target)
    if action in ("spec", "procedure"):
        wanted = "docs/specs/" if action == "spec" else "docs/"
        if not target.startswith(wanted):
            errors.append(f"{sid}: {action} target must be under {wanted}: {target}")
            return ""
    else:
        name = rule_file.rsplit("/", 1)[-1]
        if target.rsplit("/", 1)[-1] != name or "/" not in target:
            errors.append(f"{sid}: nested target must be <folder>/{name}: {target}")
            return ""
        if not (root / target).parent.is_dir():
            errors.append(f"{sid}: folder does not exist: {target.rsplit('/', 1)[0]}")
            return ""
    original(target)  # read now so that an existing file keeps its line ends
    targets.setdefault(target, []).append((quote, text))
    return _rel_link(root, rule_file, target)


def apply(config, write: bool = False, approve_drop=(), approve=()) -> dict:
    """Plan (and with ``write`` perform) the moves; the result lists errors, notes and diffs."""
    result = _plan_changes(config, set(approve_drop), set(approve))
    result["diffs"] = []
    for rel, (before, after, _eol, is_new) in sorted(result["files"].items()):
        if before == after:
            continue
        diff = difflib.unified_diff(
            before, after, "/dev/null" if is_new else f"a/{rel}", f"b/{rel}", lineterm=""
        )
        result["diffs"].append((rel, "\n".join(diff)))
    if write and not result["errors"]:
        backup = config.root / ONBOARD_DIR / "backup"
        for rel, (before, after, eol, _new) in result["files"].items():
            if before == after:
                continue
            path = config.root / rel
            if path.is_file():
                saved = backup / rel
                saved.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, saved)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(_join(after).replace("\n", eol).encode("utf-8"))
    return result


def run_command(config, write: bool, approve_drop, approve=()) -> int:
    result = apply(config, write=write, approve_drop=approve_drop, approve=approve)
    for note in result["notes"]:
        print(f"NOTE     {note}")
    for line in result["errors"]:
        print(f"ERROR    {line}")
    if result["errors"]:
        print("-- onboard rules: errors found, nothing written")
        return 1
    for _rel, diff in result["diffs"]:
        print(diff)
    c = result["counts"]
    print(
        f"-- onboard rules: {c['moved']} section(s) moved, {c['dropped']} dropped, "
        f"{c['kept']} kept, {c['low']} low-confidence kept, "
        f"{c['unapproved_drop']} drop(s) awaiting approval, {len(result['diffs'])} file(s) "
        + ("written (originals in .pbrain/onboard/backup/)" if write else "would change")
    )
    for over in result["over"]:
        way = (
            f"approve low-confidence items with `--approve {' '.join(over['low'])}`, or, "
            if over["low"]
            else ""
        )
        print(
            f"OVER     {over['path']} ~{over['tokens']:,} tok after these changes "
            f"(budget {config.rules.max_tokens:,}): {way}if this size is accepted, "
            "raise `[rules] max_tokens` in pbrain.toml"
        )
    if not write and result["diffs"]:
        print(
            "dry run: nothing written; add --write (and --approve ID for low-confidence items, "
            "--approve-drop ID for drops) to apply"
        )
    return 0


# ---------------------------------------------------------------------------------------------
# pbrain check


def moved_links(config, entry: dict) -> list[str]:
    """Targets of the links inside the moved block of one rule file, as written."""
    try:
        text, _ = _read_normalized(config.root / entry["path"])
    except OSError:
        return []
    lines = _lines(text)
    out = []
    for line, kind in zip(lines, _scan(lines), strict=True):
        if kind == "moved":
            out += LINK.findall(line)
    return out


def check_rule_files(
    config, paths: list[str], everything: bool = False
) -> tuple[list[str], list[str]]:
    """``(errors, warnings)``: dead links in moved blocks (always), files over budget (changed)."""
    errors: list[str] = []
    warnings: list[str] = []
    changed = set(paths)
    limit = config.rules.max_tokens
    for entry in rule_files(config):
        folder = (config.root / entry["path"]).parent
        for link in moved_links(config, entry):
            name = unquote(link.split("#", 1)[0])
            if not name or "://" in name or name.startswith("mailto:"):
                continue
            if not (folder / name).exists():
                errors.append(
                    f"rules: {entry['path']}: moved-block link {link} does not exist "
                    "(file renamed or deleted: update the 'Read when relevant' block)"
                )
        touched = entry["path"] in changed or any(i["path"] in changed for i in entry["imports"])
        if (everything or touched) and entry["tokens"] > limit:
            warnings.append(
                f"rules: {entry['path']} ~{entry['tokens']:,} tokens (budget {limit:,}): "
                "move knowledge out with `pbrain onboard plan`; see `pbrain onboard guide`"
            )
    return errors, warnings
