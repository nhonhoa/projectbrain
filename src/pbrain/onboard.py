"""``pbrain onboard``: prepare the first wiki of a project that already has docs and code.

The reading is done by agents, following the procedure that ``guide`` prints (cheap subagents over
the batches). It ships with pbrain instead of being an installed skill: onboarding happens about
once per project, and a skill's description would sit in every session of every project. This
module only does the parts that must be exact and repeatable, with no LLM:

- ``guide``   print the procedure for the agent.
- ``brief``   print the complete prompt of the extraction subagent for one batch.
- ``plan``    list the documents (and code comments that carry a reason) worth reading, estimate
  their size, pack them into batches small enough for a cheap model, and write
  ``.pbrain/onboard/plan.json``. Each agent rule file over the ``[rules]`` token budget gets a
  ``rules`` batch of its own.
- ``status``  which batches have a candidate file yet, and how many candidates each holds.
- ``done``    close an onboarding requested by ``pbrain init --onboard`` (stops the reminder that
  the session-start hook shows while ``.pbrain/onboard/pending`` exists).
- ``verify``  check the candidate files the subagents wrote: required fields, allowed values, and
  that every ``quote`` really occurs in its ``source``. A candidate that fails is not used; its
  batch is read again by a stronger model.
- ``rules``   move the knowledge the subagents classified out of over-long agent rule files
  (see ``rules.py``); a dry run unless ``--write``.

Candidates are JSON lines in ``.pbrain/onboard/candidates/<batch>.jsonl``. The directory carries its
own ``.gitignore``: drafts are not project knowledge until they become wiki pages.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

from .gitutil import git
from .init import _template as _packaged
from .text import words

ONBOARD_DIR = ".pbrain/onboard"
DOC_SUFFIXES = (".md", ".markdown", ".rst", ".txt", ".adoc")
CODE_SUFFIXES = (".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".java", ".cs", ".rb", ".php", ".sql")
SKIP_PARTS = {
    "node_modules",
    "venv",
    ".venv",
    "env",
    "dist",
    "build",
    "site-packages",
    "vendor",
    "third_party",
    ".git",
    ".pbrain",
    "__pycache__",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
}
SKIP_NAMES = {"LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING", "requirements.txt"}
# Agent rule files are never document sources: agents read them every session already, and
# `pbrain init` writes into them. When over budget they get their own `rules` batches (rules.py).
RULE_FILES = {"CLAUDE.md", "AGENTS.md", "GEMINI.md"}
# Comments that usually say *why*: the knowledge the code itself does not show.
NOTE = re.compile(r"(#|//|--|/\*|\*)\s*(NOTE|WHY|HACK|FIXME|XXX|WARNING|IMPORTANT|BUSINESS)\b[:\s]")
KINDS = {"concept", "feature", "rule", "decision", "contract", "gotcha"}
CONFIDENCE = {"high", "low"}
REQUIRED = ("id", "kind", "title", "claim", "source", "quote", "topic", "confidence")
RULES_REQUIRED = ("id", "source", "action", "quote", "confidence", "reason")
CHARS_PER_TOKEN = 4  # rough; only used to size batches
MAX_DOC_BYTES = 400_000
DEFAULT_BUDGET = 30_000


def _files(root: Path) -> list[str]:
    """Project files as posix paths: tracked and untracked-but-not-ignored, else a plain walk."""
    out = git(root, "ls-files", "--cached", "--others", "--exclude-standard", "-z")
    if out is not None:
        names = [n for n in out.split("\0") if n]
    else:
        names = []
        for folder, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in SKIP_PARTS and not d.startswith(".")]
            rel = Path(folder).relative_to(root)
            names += [(rel / f).as_posix() for f in files]
    return sorted(n for n in names if not SKIP_PARTS.intersection(n.split("/")))


def _tokens(chars: int) -> int:
    return max(1, chars // CHARS_PER_TOKEN)


def _note_lines(path: Path) -> list[int]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return [i for i, line in enumerate(text.splitlines(), 1) if NOTE.search(line)]


def sources(config) -> list[dict]:
    """Documents and annotated code files to read, each ``{path, kind, tokens[, lines]}``."""
    root = config.root
    wiki = config.wiki_dir.relative_to(root).as_posix().rstrip("/") + "/"
    found, seen = [], set()
    for rel in _files(root):
        name = rel.rsplit("/", 1)[-1]
        if rel.startswith(wiki) or name in SKIP_NAMES or name in RULE_FILES:
            continue
        path = root / rel
        try:
            size = path.stat().st_size
        except OSError:
            continue
        if rel.lower().endswith(DOC_SUFFIXES) and 0 < size <= MAX_DOC_BYTES:
            digest = hashlib.sha1(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            if digest in seen:  # generated or copied file: reading the first one is enough
                continue
            seen.add(digest)
            found.append({"path": rel, "kind": "doc", "tokens": _tokens(size)})
        elif rel.lower().endswith(CODE_SUFFIXES):
            lines = _note_lines(path)
            if lines:
                # the reader sees each note with a few lines around it, not the whole file
                found.append(
                    {"path": rel, "kind": "notes", "lines": lines, "tokens": 60 * len(lines)}
                )
    return found


def batches(items: list[dict], budget: int) -> list[dict]:
    """Pack sources in path order into batches of about ``budget`` tokens; docs and notes apart."""
    result = []
    for kind in ("doc", "notes"):
        current, size = [], 0
        for item in (i for i in items if i["kind"] == kind):
            if current and size + item["tokens"] > budget:
                result.append((kind, current, size))
                current, size = [], 0
            current.append(item)
            size += item["tokens"]
        if current:
            result.append((kind, current, size))
    return [
        {"id": f"b{n:02d}", "kind": kind, "tokens": size, "sources": items}
        for n, (kind, items, size) in enumerate(result, 1)
    ]


def _wiki_state(config) -> dict:
    from . import wiki

    pages = []
    if config.wiki_dir.is_dir():
        for page in sorted(config.wiki_dir.glob("*.md")):
            if page.name in wiki.RESERVED:
                continue
            meta = wiki.parse_front_matter(page.read_text(encoding="utf-8", errors="replace")) or {}
            pages.append(
                {"page": page.name, "title": meta.get("title", ""), "topic": meta.get("topic", "")}
            )
    topics = [{"slug": slug, "title": title} for slug, title, _ in config.wiki.topics]
    return {"pages": pages, "topics": topics}


def _dir(config) -> Path:
    path = config.root / ONBOARD_DIR
    (path / "candidates").mkdir(parents=True, exist_ok=True)
    ignore = path / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n", encoding="utf-8")
    return path


def plan(config, budget: int = DEFAULT_BUDGET) -> dict:
    from . import rules

    items = sources(config)
    rule_list = rules.rule_files(config)
    doc_batches = batches(items, budget)
    all_batches = doc_batches + rules.rule_batches(config, rule_list, len(doc_batches) + 1)
    result = {
        "format": "pbrain-onboard/1",
        "budget": budget,
        "lang": config.wiki.lang or "",  # language of the claims: the wiki's, not the sources'
        "candidates_dir": f"{ONBOARD_DIR}/candidates",
        "tokens": sum(b["tokens"] for b in all_batches),
        "batches": all_batches,
        "rules": rule_list,
        "wiki": _wiki_state(config),
    }
    out = _dir(config) / "plan.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return result


PENDING = "pending"


def wiki_is_empty(config) -> bool:
    from . import wiki

    folder = config.wiki_dir
    return not folder.is_dir() or not any(p.name not in wiki.RESERVED for p in folder.glob("*.md"))


def documents(config) -> list[str]:
    """Document paths worth seeding a wiki from (agent rule files never are: see rules.py)."""
    return [s["path"] for s in sources(config) if s["kind"] == "doc"]


def request(config) -> dict:
    """Plan now and leave a marker: the next agent session is asked to run the onboarding."""
    result = plan(config)
    (config.root / ONBOARD_DIR / PENDING).write_text(
        "Onboarding requested by `pbrain init`. `pbrain onboard done` removes this file.\n",
        encoding="utf-8",
    )
    return result


def is_pending(config) -> bool:
    return (config.root / ONBOARD_DIR / PENDING).is_file()


def reminder(config) -> str | None:
    """Session-start line while an onboarding requested at install is not finished."""
    if not is_pending(config):
        return None
    rows = status(config)
    todo = sum(1 for r in rows if r["candidates"] is None)
    return (
        f"pbrain onboarding is pending: the user asked at install to seed the wiki from the "
        f"project's documents or to slim over-long agent rule files ({len(rows)} batch(es), "
        f"{todo} not read yet; plan in "
        f"{ONBOARD_DIR}/plan.json). At a good moment, offer to do it now or later. To do it, run "
        "`pbrain onboard guide` and follow it. If the user does not want it, run "
        "`pbrain onboard done`."
    )


def guide() -> str:
    return _packaged("onboard/guide.md")


def brief(config, batch_id: str) -> str | None:
    """Complete prompt of the extraction subagent for one batch; None when the batch is unknown."""
    current = load_plan(config) or {"batches": [], "wiki": {"topics": []}}
    batch = next((b for b in current["batches"] if b["id"] == batch_id), None)
    if batch is None:
        return None
    if batch["kind"] == "rules":
        from . import rules

        output = (config.root / ONBOARD_DIR / "candidates" / f"{batch_id}.jsonl").as_posix()
        return _packaged("onboard/brief_rules.md").format(
            batch=batch_id,
            root=config.root.as_posix(),
            rule_file=batch["rule_file"],
            sources=rules.rules_sources_text(batch),
            topics=", ".join(f"{t['slug']} ({t['title']})" for t in current["wiki"]["topics"])
            or "none yet",
            lang=current.get("lang")
            or "the language of the project's wiki pages or agent rules (CLAUDE.md, AGENTS.md)",
            output=output,
            sections=len(rules.section_ids(batch)),
        )
    sources = []
    for item in batch["sources"]:
        if item["kind"] == "notes":
            lines = ", ".join(str(n) for n in item["lines"])
            sources.append(f"- {item['path']}: lines {lines}, each with 3 lines around it")
        else:
            sources.append(f"- {item['path']}")
    topics = ", ".join(f"{t['slug']} ({t['title']})" for t in current["wiki"]["topics"])
    lang = current.get("lang") or (
        "the language of the project's wiki pages or agent rules (CLAUDE.md, AGENTS.md)"
    )
    output = (config.root / ONBOARD_DIR / "candidates" / f"{batch_id}.jsonl").as_posix()
    return _packaged("onboard/brief.md").format(
        batch=batch_id,
        root=config.root.as_posix(),
        sources="\n".join(sources),
        topics=topics or "none yet",
        lang=lang,
        output=output,
    )


def load_plan(config) -> dict | None:
    try:
        return json.loads((config.root / ONBOARD_DIR / "plan.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _flat(text: str) -> str:
    """Text compared for quotes: words only, accents and case dropped.

    Line wrapping in the source therefore does not matter.
    """
    return " ".join(words(text))


def _check_quote(config, item: dict, cache: dict) -> str | None:
    """Error text when ``item["quote"]`` is not copied from ``item["source"]``, else None."""
    source = item["source"].replace("\\", "/")
    if source not in cache:
        file = (config.root / source).resolve()
        inside = file.is_relative_to(config.root.resolve())
        cache[source] = (
            _flat(file.read_text(encoding="utf-8", errors="replace"))
            if inside and file.is_file()
            else None
        )
    if cache[source] is None:
        return f"source not found in the project: {source}"
    quote = _flat(item["quote"])
    if len(quote.split()) < 3:
        return "quote too short (at least 3 words copied from the source)"
    if f" {quote} " not in f" {cache[source]} ":
        return f"quote not found in {source}"
    return None


def _rules_error(item: dict, ids: set[str], seen: set[str]) -> str | None:
    """Error text for a rules candidate (``action`` field), else None."""
    from .rules import ACTION_FIELDS, ACTIONS

    action = item["action"]
    if action not in ACTIONS:
        return f"action must be one of {', '.join(ACTIONS)}"
    if action == "keep" and item.get("confidence") not in CONFIDENCE:
        # keeping is the safe default: a stray confidence value is not worth a rerun of the batch
        item["confidence"] = "low"
    if item.get("confidence") not in CONFIDENCE:
        return "confidence must be high or low"

    need = [*RULES_REQUIRED, *ACTION_FIELDS[action]]
    missing = [k for k in need if not isinstance(item.get(k), str) or not item[k].strip()]
    if missing:
        return f"missing or empty: {', '.join(missing)}"
    if action == "wiki" and item["kind"] not in KINDS:
        return f"kind must be one of {', '.join(sorted(KINDS))}"
    if item["id"] not in ids:
        return f"id is not a section id of the plan: {item['id']}"
    if item["id"] in seen:
        return f"more than one candidate for section {item['id']}"
    return None


def verify_file(config, path: Path, cache: dict) -> tuple[list[dict], list[str]]:
    """``(good candidates, error lines)`` for one candidate file."""
    good, errors = [], []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        return [], [f"{path.name}: cannot read: {error}"]
    current = load_plan(config) or {"batches": []}
    from .rules import section_ids

    ids = {i for b in current["batches"] if b["kind"] == "rules" for i in section_ids(b)}
    batch = next((b for b in current["batches"] if b["id"] == path.stem), None)
    in_rules_batch = bool(batch and batch["kind"] == "rules")
    seen: set[str] = set()
    for n, line in enumerate(lines, 1):
        if not line.strip():
            continue
        where = f"{path.name}:{n}"
        try:
            item = json.loads(line)
        except ValueError:
            errors.append(f"{where}: not a JSON object")
            continue
        if not isinstance(item, dict):
            errors.append(f"{where}: not a JSON object")
            continue
        if "action" in item or in_rules_batch:
            if "action" not in item:
                errors.append(f"{where}: a rules batch needs one candidate per section (action)")
                continue
            problem = _rules_error(item, ids, seen) if isinstance(item["action"], str) else None
            if not isinstance(item["action"], str):
                problem = "action must be a string"
            problem = problem or _check_quote(config, item, cache)
            if not problem and item["action"] == "link" and batch is not None:
                from .rules import link_problem

                problem = link_problem(config, item, batch)
            if problem:
                errors.append(f"{where}: {problem}")
                continue
            seen.add(item["id"])
            good.append(item)
            continue
        missing = [k for k in REQUIRED if not isinstance(item.get(k), str) or not item[k].strip()]
        if missing:
            errors.append(f"{where}: missing or empty: {', '.join(missing)}")
            continue
        if item["kind"] not in KINDS:
            errors.append(f"{where}: kind must be one of {', '.join(sorted(KINDS))}")
            continue
        if item["confidence"] not in CONFIDENCE:
            errors.append(f"{where}: confidence must be high or low")
            continue
        problem = _check_quote(config, item, cache)
        if problem:
            errors.append(f"{where}: {problem}")
            continue
        good.append(item)
    if in_rules_batch:
        have = set()
        for line in lines:
            try:
                value = json.loads(line)
                have.add(value.get("id"))
            except (ValueError, AttributeError):
                continue
        missing_ids = [i for i in section_ids(batch) if i not in have]
        if missing_ids:
            errors.append(
                f"{path.name}: no candidate for section(s): {', '.join(missing_ids)} "
                "(every section needs one, `keep` when unsure)"
            )
    return good, errors


def verify(config) -> dict:
    folder = config.root / ONBOARD_DIR / "candidates"
    cache: dict = {}
    report = {"good": 0, "rules": 0, "doubts": [], "errors": [], "files": 0}
    for path in sorted(folder.glob("*.jsonl")) if folder.is_dir() else []:
        report["files"] += 1
        good, errors = verify_file(config, path, cache)
        report["good"] += len(good)
        report["rules"] += sum(1 for i in good if "action" in i)
        report["errors"] += errors
        report["doubts"] += [
            {
                "id": i["id"],
                "title": i.get("title") or i.get("heading") or i["id"],
                "why": i.get("doubt") or i.get("reason") or "low confidence",
            }
            for i in good
            if (i["confidence"] == "low" and i.get("action") != "keep") or i.get("doubt")
        ]
    return report


def status(config) -> list[dict]:
    current = load_plan(config) or {"batches": []}
    folder = config.root / ONBOARD_DIR / "candidates"
    rows = []
    for batch in current["batches"]:
        file = folder / f"{batch['id']}.jsonl"
        count = None
        if file.is_file():
            count = sum(1 for line in file.read_text(encoding="utf-8").splitlines() if line.strip())
        rows.append(
            {
                "id": batch["id"],
                "kind": batch["kind"],
                "tokens": batch["tokens"],
                "sources": len(batch["sources"]),
                "candidates": count,
            }
        )
    return rows


def _command(args, config) -> int:
    if args.action == "guide":
        print(guide())
        return 0
    if args.action == "brief":
        text = brief(config, args.batch or "")
        if text is None:
            print("unknown batch: give a batch id from `pbrain onboard status`")
            return 2
        print(text)
        return 0
    if args.action == "plan":
        result = plan(config, args.budget)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=1))
            return 0
        from . import rules

        docs = sum(1 for b in result["batches"] for s in b["sources"] if s["kind"] == "doc")
        notes = sum(1 for b in result["batches"] for s in b["sources"] if s["kind"] == "notes")
        print(f"sources  {docs} document(s), {notes} code file(s) with notes")
        for entry in result["rules"]:
            print(f"rules    {rules.budget_line(config, entry)}")
        print(f"size     about {result['tokens']:,} tokens in {len(result['batches'])} batch(es)")
        for batch in result["batches"]:
            first = batch["sources"][0]["path"]
            more = len(batch["sources"]) - 1
            print(
                f"  {batch['id']}  {batch['kind']:<5} ~{batch['tokens']:>6,} tok  {first}"
                + (f" (+{more})" if more else "")
            )
        wiki = result["wiki"]
        print(f"wiki     {len(wiki['pages'])} page(s), {len(wiki['topics'])} declared topic(s)")
        print(f"plan     {ONBOARD_DIR}/plan.json")
        return 0
    if args.action == "done":
        marker = config.root / ONBOARD_DIR / PENDING
        if marker.is_file():
            marker.unlink()
            print("onboarding closed: the session-start reminder stops")
        else:
            print("no onboarding pending")
        return 0
    if args.action == "status":
        rows = status(config)
        if args.json:
            print(json.dumps(rows, ensure_ascii=False))
            return 0
        if not rows:
            print("no plan yet: run `pbrain onboard plan`")
        for row in rows:
            done = "todo" if row["candidates"] is None else f"{row['candidates']} candidate(s)"
            print(f"{row['id']}  {row['kind']:<5} {row['sources']:>3} source(s)  {done}")
        return 0
    if args.action == "rules":
        from . import rules

        return rules.run_command(config, args.write, args.approve_drop or [], args.approve or [])
    report = verify(config)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
    else:
        for line in report["errors"]:
            print(f"ERROR    {line}")
        for doubt in report["doubts"]:
            print(f"DOUBT    {doubt['id']}: {doubt['title']} ({doubt['why']})")
        print(
            f"-- onboard verify: {report['files']} file(s), {report['good']} good, "
            f"{len(report['errors'])} error(s), {len(report['doubts'])} doubt(s)"
            + (f", {report['rules']} rules candidate(s)" if report["rules"] else "")
        )
    return 1 if report["errors"] else 0


def add_parser(subparsers) -> None:
    parser = subparsers.add_parser(
        "onboard", help="Seed the first wiki of an existing project (start with `guide`)."
    )
    parser.add_argument(
        "action",
        choices=("guide", "plan", "status", "brief", "verify", "rules", "done"),
        help="guide: the procedure for the agent; brief BATCH: one subagent's prompt; "
        "rules: move classified sections out of over-long agent rule files (dry run unless "
        "--write); done: stop the session-start reminder left by `pbrain init --onboard`.",
    )
    parser.add_argument("batch", nargs="?", help="Batch id, for `brief`.")
    parser.add_argument(
        "--budget",
        type=int,
        default=DEFAULT_BUDGET,
        help=f"Tokens per batch (default {DEFAULT_BUDGET:,}).",
    )
    parser.add_argument("--json", action="store_true", help="Machine-readable output.")
    parser.add_argument("--write", action="store_true", help="With `rules`: apply the changes.")
    parser.add_argument(
        "--approve",
        nargs="+",
        action="extend",
        metavar="ID",
        help="With `rules`: ids of low-confidence items to apply like high-confidence ones.",
    )
    parser.add_argument(
        "--approve-drop",
        nargs="+",
        action="extend",
        metavar="ID",
        help="With `rules`: section ids whose `drop` the user approved.",
    )
    parser.set_defaults(func=_command)
