"""``pbrain packs``: shared working rules a project opts into.

A pack is one markdown file with front matter (``title``, ``summary``, and either ``load: always``
or ``when: <situation>``). Packs ship with pbrain; a repo listed in ``extends`` may add its own in
``packs/``. Its pack replaces a pbrain pack of the same name, or, with ``merge: append``, is added
after it under "Additions (<repo>)". The first ``extends`` repo that replaces a name wins; the
packs it hides in later repos are reported (``resolution_notes``).

A rule (one list item) that something must point at ends with ``{#slug}``: its id is
``<pack>/<slug>``, rendered as ``(#slug)``, and ``rule_fingerprint`` is the hash of its text. A
project departs from an inherited rule with ``[[packs.override]]`` in ``pbrain.toml`` (``rule``,
``action`` replace|drop, ``text``, ``reason``, ``approved``, ``seen``); ``seen`` is the fingerprint
of the rule when the override was last reviewed, so a change of the parent rule shows as drift
until ``pbrain packs confirm`` records the new one.

``[packs]`` in ``pbrain.toml`` names the chosen packs. ``sync`` writes them into the project: the
text of the always-loaded packs goes between markers in the agent rule files, the others become
files under ``[packs] dir`` linked from that block with the situation in which to read them. So an
agent that never runs pbrain still gets them.

Nothing changes in a project until someone runs ``add``, ``remove`` or ``sync``: session start and
``pbrain check`` only say that an update is waiting.
"""

from __future__ import annotations

import dataclasses
import hashlib
import os
import re
import sys
import tomllib
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from . import __version__, ecosystem, versions
from . import config as config_module
from .config import CONFIG_NAME
from .init import checked_toml, table_header
from .wiki import parse_front_matter

START = "<!-- pbrain:packs:start -->"
END = "<!-- pbrain:packs:end -->"
SOURCE_DIR = "packs"  # inside an `extends` repo
BUILTIN = "pbrain"
RULE_FILES = ("CLAUDE.md", "AGENTS.md", "GEMINI.md")
NAME = re.compile(r"^[a-z0-9][a-z0-9-]*$")
HEADER = re.compile(r"^<!-- pbrain:pack (\S+) version=(\S+) hash=([0-9a-f]+)\b.*-->$")
BLOCK_VERSION = re.compile(r"<!-- pbrain:packs-version (\S+) -->")
STAMP = re.compile(r"(packs-version |version=)\S+")
APPEND = "append"
PRIVATE_LABEL = "private share"  # what a public project prints instead of a repo name
RULE_MARK = re.compile(r"[ \t]*\{#([a-z0-9][a-z0-9-]*)\}")
LIST_ITEM = re.compile(r"^([ \t]*)(?:[-*+]|\d+[.)])[ \t]+")
RULE_ID = re.compile(r"^([a-z0-9][a-z0-9-]*)/([a-z0-9][a-z0-9-]*)$")
ACTIONS = ("replace", "drop")
OVERRIDE_HEADER = re.compile(
    r"(?m)^[ \t]*\[\[[ \t]*packs[ \t]*\.[ \t]*override[ \t]*\]\][ \t]*(?:#.*)?$"
)


@dataclass(frozen=True)
class Pack:
    name: str
    title: str
    summary: str
    when: str
    always: bool
    body: str
    source: str  # "pbrain" or the name of an `extends` repo
    merge: str = "replace"  # "append": added after the pack of the same name further down
    additions: tuple[tuple[str, str], ...] = ()  # (extends repo, body) appended to ``body``


def _parse(name: str, text: str, source: str) -> Pack | None:
    text = text.replace("\r\n", "\n")
    meta = parse_front_matter(text)
    if meta is None or not NAME.match(name):
        return None
    body = text.split("\n---", 1)[1].split("\n", 1)[-1].strip()
    always = str(meta.get("load") or "") == "always"
    when = str(meta.get("when") or "")
    merge = APPEND if str(meta.get("merge") or "") == APPEND else "replace"
    if not body or not (always or when or merge == APPEND):
        return None
    return Pack(
        name=name,
        # An addition keeps the title of the pack it joins, so leave it empty when not given.
        title=str(meta.get("title") or ("" if merge == APPEND else name)),
        summary=str(meta.get("summary") or ""),
        when=when,
        always=always,
        body=body,
        source=source,
        merge=merge,
    )


def _resolve(config) -> tuple[dict[str, Pack], list[tuple[str, str]]]:
    """``(packs by name, [(name, note)])``: replacement and additions applied, in source order."""
    candidates: dict[str, list[Pack]] = {}
    folders = [(s["name"], s["path"] / SOURCE_DIR) for s in ecosystem.sources(config)]
    folders.append((BUILTIN, resources.files("pbrain").joinpath("templates", "packs")))
    for source, folder in folders:
        if not folder.is_dir():
            continue
        for item in sorted(folder.iterdir(), key=lambda p: p.name):
            if not item.name.endswith(".md"):
                continue
            pack = _parse(item.name[:-3], item.read_text(encoding="utf-8"), source)
            if pack:
                candidates.setdefault(pack.name, []).append(pack)
    found: dict[str, Pack] = {}
    notes: list[tuple[str, str]] = []
    for name, items in candidates.items():
        base = next((p for p in items if p.merge != APPEND), None)
        if base is None:
            where = ", ".join(p.source for p in items)
            notes.append((name, f"pack {name} in {where} has `merge: append` but nothing to "
                                "append to; ignored"))  # fmt: skip
            continue
        stop = items.index(base)
        adds = items[:stop]
        for hidden in items[stop + 1 :]:
            if hidden.source != BUILTIN:
                notes.append((name, f"pack {name} of {hidden.source} is not used: {base.source} "
                                    "replaces it first (order of `extends`)"))  # fmt: skip
        if adds:
            # An addition may give its own title, summary or situation; the first one given wins.
            fields = {
                field: next((getattr(p, field) for p in adds if getattr(p, field)), None)
                for field in ("title", "summary", "when")
            }
            base = dataclasses.replace(
                base,
                **{k: v for k, v in fields.items() if v},
                additions=tuple((p.source, p.body) for p in adds),
            )
        found[name] = base
    return found, notes


def available(config) -> dict[str, Pack]:
    """Every pack this project can choose, with the additions of ``extends`` repos applied."""
    return _resolve(config)[0]


def resolution_notes(config) -> list[tuple[str, str]]:
    """``(pack name, note)``: a pack hidden by another ``extends`` repo, or with nothing to join."""
    return _resolve(config)[1]


# ---------------------------------------------------------------- rules and overrides


def fingerprint(text: str) -> str:
    """Hash (10 hex chars) of a rule's text, whitespace normalized."""
    return hashlib.sha256(" ".join(text.split()).encode("utf-8")).hexdigest()[:10]


def _items(lines: list[str]) -> list[tuple[int, int, str]]:
    """``(first line, end line, indent)`` of each list item: a bullet and its indented lines."""
    items, current = [], None
    for number, line in enumerate(lines):
        bullet = LIST_ITEM.match(line)
        if bullet:
            if current:
                items.append(current)
            current = (number, number + 1, bullet.group(1))
        elif current and line.strip() and len(line) - len(line.lstrip()) > len(current[2]):
            current = (current[0], number + 1, current[2])
        elif current:
            items.append(current)
            current = None
    if current:
        items.append(current)
    return items


def _rules_in(text: str) -> dict[str, tuple[int, int, str, str]]:
    """``{slug: (first line, end line, indent, rule text)}`` of the items that carry ``{#slug}``."""
    lines = text.split("\n")
    rules = {}
    for first, end, indent in _items(lines):
        chunk = "\n".join(lines[first:end])
        mark = RULE_MARK.search(chunk)
        if mark and mark.group(1) not in rules:
            plain = LIST_ITEM.sub("", RULE_MARK.sub("", chunk), count=1)
            rules[mark.group(1)] = (first, end, indent, plain)
    return rules


def _composed(config, pack: Pack, level: int) -> str:
    """The pack body with its additions, each under a heading of ``level``."""
    parts = [pack.body]
    for source, body in pack.additions:
        label = PRIVATE_LABEL if config.privacy.public else source
        parts += [f"{'#' * level} Additions ({label})", body]
    return "\n\n".join(parts)


def pack_rules(config, pack: Pack) -> dict[str, str]:
    """``{slug: rule text}`` of the rules of ``pack`` that have an id."""
    return {slug: rule[3] for slug, rule in _rules_in(_composed(config, pack, 2)).items()}


def rule_fingerprint(config, rule_id: str) -> str | None:
    """Fingerprint of the current text of rule ``<pack>/<slug>``; None if there is no such rule.

    A project's own register (tests, a rules file) can pin it, to turn red when the rule changes.
    """
    match = RULE_ID.match(rule_id)
    pack = available(config).get(match.group(1)) if match else None
    text = pack_rules(config, pack).get(match.group(2)) if pack else None
    return fingerprint(text) if text is not None else None


def _check_overrides(config, packs: dict[str, Pack]):
    """``(valid overrides by rule id, errors, drift warnings)``."""
    valid: dict[str, dict] = {}
    errors: list[str] = []
    drift: list[str] = []
    for entry in config.packs.override:
        if not isinstance(entry, dict):
            errors.append("override: each [[packs.override]] must be a table")
            continue
        rule_id = str(entry.get("rule") or "")
        match = RULE_ID.match(rule_id)
        if not match:
            errors.append(f"override {rule_id or '?'}: `rule` must be <pack>/<slug>")
            continue
        name, slug = match.groups()
        action = str(entry.get("action") or "replace")
        if rule_id in valid:
            errors.append(f"override {rule_id}: given more than once")
        elif name not in config.packs.use:
            errors.append(f"override {rule_id}: pack {name} is not chosen in [packs] use")
        elif name not in packs:
            continue  # an unknown chosen pack is reported (and blocks sync) on its own
        elif slug not in (rules := pack_rules(config, packs[name])):
            errors.append(f"override {rule_id}: pack {name} has no rule {{#{slug}}}")
        elif action not in ACTIONS:
            errors.append(f"override {rule_id}: `action` must be replace or drop, not {action}")
        elif not str(entry.get("reason") or "").strip():
            errors.append(f"override {rule_id}: give the `reason` for not following the rule")
        elif action == "replace" and not str(entry.get("text") or "").strip():
            errors.append(f'override {rule_id}: `action = "replace"` needs the `text` to follow')
        else:
            valid[rule_id] = {**entry, "action": action}
            seen, now = str(entry.get("seen") or ""), fingerprint(rules[slug])
            if not seen:
                drift.append(
                    f"override {rule_id}: DRIFT: not reviewed against the inherited rule yet; "
                    f"review it, then `pbrain packs confirm {rule_id}`"
                )
            elif seen != now:
                drift.append(
                    f"override {rule_id}: DRIFT: inherited rule changed since the review "
                    f"(seen {seen}, now {now}); review it, then `pbrain packs confirm {rule_id}`"
                )
    return valid, errors, drift


def findings(config) -> tuple[list[str], list[str]]:
    """``(errors, warnings)`` about the layering of the chosen packs, for ``pbrain check``."""
    packs, notes = _resolve(config)
    warnings = [note for name, note in notes if name in config.packs.use]
    if not config.packs.override:
        return [], warnings
    _, errors, drift = _check_overrides(config, packs)
    return errors, warnings + drift


def _render(config, pack: Pack, level: int) -> str:
    """Text of ``pack`` as written into a project: additions, short ids and overrides applied."""
    text = _composed(config, pack, level)
    overrides = _check_overrides(config, {pack.name: pack})[0] if config.packs.override else {}
    mine = {r.split("/", 1)[1]: o for r, o in overrides.items() if r.startswith(pack.name + "/")}
    if mine:
        lines = text.split("\n")
        rules = _rules_in(text)
        for slug, (first, end, indent, _) in sorted(rules.items(), key=lambda r: -r[1][0]):
            entry = mine.get(slug)
            if entry is None:
                continue
            reason = " ".join(str(entry["reason"]).split())
            if entry["action"] == "drop":
                said = "Not followed in this project"
            else:
                said = "Project override: " + " ".join(str(entry["text"]).split())
            lines[first:end] = [f"{indent}- ~~(#{slug})~~ {said} (reason: {reason})"]
        text = "\n".join(lines)
    return RULE_MARK.sub(lambda m: f" (#{m.group(1)})", text)


def _digest(text: str) -> str:
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()[:12]


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def pack_file(config, pack: Pack) -> str:
    """Text of the generated file of an on-demand pack, with a header that proves we wrote it."""
    body = f"# {pack.title}\n\nRead when {pack.when}.\n\n{_render(config, pack, 2)}\n"
    return (
        f"<!-- pbrain:pack {pack.name} version={__version__} hash={_digest(body)} "
        "generated by `pbrain packs sync`, do not edit -->\n" + body
    )


def _split_file(text: str):
    """``(version, recorded hash, body)`` of a generated pack file; None for any other file."""
    first, _, body = text.replace("\r\n", "\n").partition("\n")
    match = HEADER.match(first.strip())
    return (match.group(2), match.group(3), body) if match else None


def render_block(config, chosen: list[Pack], rule_file: str) -> str:
    lines = [
        START,
        f"<!-- pbrain:packs-version {__version__} -->",
        "## Shared rules",
        "",
        "Chosen in `pbrain.toml` `[packs]`, written by `pbrain packs sync`; edit outside the "
        "markers. Rules of this project and instructions of the user win over these.",
    ]
    for pack in (p for p in chosen if p.always):
        lines += ["", f"### {pack.title}", "", _render(config, pack, 4)]
    linked = [p for p in chosen if not p.always]
    if linked:
        lines += ["", "Before the matching work, read the linked file:", ""]
        folder = (config.root / rule_file).parent
        for pack in linked:
            target = config.root / config.packs.dir / f"{pack.name}.md"
            link = Path(os.path.relpath(target, folder)).as_posix().replace(" ", "%20")
            lines.append(f"- When {pack.when}: [{pack.title}]({link})")
    return "\n".join([*lines, END])


def _block_span(text: str) -> tuple[int, int] | None:
    start = text.find(START)
    end = text.find(END, start + 1)
    return None if start < 0 or end < 0 else (start, end + len(END))


def _with_block(text: str, block: str) -> str:
    """``text`` with the packs block replaced, appended, or (``block == ""``) removed."""
    span = _block_span(text)
    if span:
        head, tail = text[: span[0]], text[span[1] :]
        if block:
            return head + block + tail
        parts = [p for p in (head.rstrip("\n"), tail.strip("\n")) if p]
        return "\n\n".join(parts) + "\n" if parts else ""
    if not block:
        return text
    return (text.rstrip("\n") + "\n\n" if text.strip() else "") + block + "\n"


def target_files(config) -> list[str]:
    """Rule files that get the block: ``[packs] files``, else those holding it, else one default."""
    if config.packs.files:
        return list(config.packs.files)
    present = [n for n in RULE_FILES if (config.root / n).is_file()]
    holding = [n for n in present if _block_span(_read(config.root / n))]
    return holding or present[:1] or [RULE_FILES[0]]


def _newer(version: str) -> bool:
    theirs, mine = versions.parse(version), versions.parse(__version__)
    return bool(theirs and mine and theirs > mine)


def _same(old: str, new: str) -> bool:
    """Equal apart from the version stamp: a release that leaves a pack alone is no update."""
    return STAMP.sub("", old.replace("\r\n", "\n")) == STAMP.sub("", new)


def plan(config, force: bool = False) -> tuple[dict[Path, str | None], list[str]]:
    """What ``sync`` would do: ``({path: new text, None = delete}, notes)``."""
    packs = available(config)
    changes: dict[Path, str | None] = {}
    notes: list[str] = []
    missing = [n for n in config.packs.use if n not in packs]
    if missing:
        # Rewriting without them would silently drop rules (an `extends` repo not fetched yet).
        return {}, [f"unknown pack(s): {', '.join(missing)}; nothing written (try `pbrain sync`)"]
    if config.packs.override:
        errors = _check_overrides(config, packs)[1]
        if errors:  # rewriting would silently drop or misplace the project's own departures
            return {}, [f"{e}; nothing written" for e in errors]
    chosen = [packs[n] for n in config.packs.use]
    files = target_files(config) if chosen else []
    for name in sorted({*files, *RULE_FILES, *config.packs.files}):
        path = config.root / name
        text = _read(path)
        if not text and name not in files:
            continue
        stamp = BLOCK_VERSION.search(text)
        if stamp and _newer(stamp.group(1)) and not force:
            return {}, [f"kept     {name}: written by pbrain {stamp.group(1)}, newer than this one"]
        new = _with_block(text, render_block(config, chosen, name) if name in files else "")
        if not _same(text, new):
            changes[path] = new
    folder = config.root / config.packs.dir
    wanted = {f"{p.name}.md": p for p in chosen if not p.always}
    existing = sorted(p.name for p in folder.glob("*.md")) if folder.is_dir() else []
    for name in sorted({*existing, *wanted}):
        path = folder / name
        text = _read(path)
        parts = _split_file(text) if text else None
        if name not in wanted and parts is None:
            continue  # not ours
        edited = bool(text) and (parts is None or _digest(parts[2]) != parts[1])
        if edited and not force:
            notes.append(
                f"kept     {config.packs.dir}/{name}: edited by hand (--force replaces it)"
            )
            continue
        if name not in wanted:
            changes[path] = None
            continue
        new = pack_file(config, wanted[name])
        if not _same(text, new):
            changes[path] = new
    return changes, notes


def sync(config, force: bool = False, dry_run: bool = False) -> list[str]:
    changes, notes = plan(config, force)
    lines = []
    for path, text in changes.items():
        relative = path.relative_to(config.root).as_posix()
        verb = "remove" if text is None else "write"
        if not dry_run:
            if text is None:
                path.unlink()
            else:
                _write(path, text)
        lines.append(f"{'would ' + verb if dry_run else verb:8} {relative}")
    return lines + notes


def outdated(config) -> list[str]:
    """Paths ``sync`` would change; empty for a project without packs."""
    if not config.packs.use:
        return []
    return [p.relative_to(config.root).as_posix() for p in plan(config)[0]]


def reminder(config) -> str:
    """Session-start line (Vietnamese, like the upgrade hint) when an update is waiting."""
    paths = outdated(config)
    if not paths:
        return ""
    return (
        f"Gói rule dùng chung có bản mới hoặc chưa ghi ({', '.join(paths)}). Chạy "
        "`pbrain packs sync`, xem diff, rồi commit."
    )


def _save_choice(config, use: list[str]):
    """Write ``[packs] use`` into pbrain.toml, keeping everything else; return the new config."""
    path = config.root / CONFIG_NAME
    text = _read(path) or f'project = "{config.root.name}"\n'
    entry = "use = [" + ", ".join(f'"{n}"' for n in use) + "]"
    table = table_header("packs").search(text)
    if table is None:
        text = text.rstrip("\n") + f"\n\n[packs]\n{entry}\n"
    else:
        following = re.compile(r"(?m)^[ \t]*\[").search(text, table.end())
        stop = following.start() if following else len(text)
        body = text[table.end() : stop]
        body, count = re.subn(r"(?ms)^[ \t]*use[ \t]*=[ \t]*\[.*?\]", entry, body, count=1)
        if not count:
            body = f"\n{entry}" + body
        text = text[: table.end()] + body + text[stop:]
    _write(path, checked_toml(text, "packs", "use", use))
    return config_module.load(config.root)


def add(config, names: list[str]) -> list[str]:
    packs = available(config)
    unknown = [n for n in names if n not in packs]
    if unknown:
        raise ValueError(f"unknown pack(s): {', '.join(unknown)}; see `pbrain packs list`")
    use = list(dict.fromkeys([*config.packs.use, *names]))
    config = _save_choice(config, use)
    return [f"chosen   {', '.join(use)} ({CONFIG_NAME})", *sync(config)]


def remove(config, names: list[str]) -> list[str]:
    absent = [n for n in names if n not in config.packs.use]
    if absent:
        raise ValueError(f"not chosen: {', '.join(absent)}")
    use = [n for n in config.packs.use if n not in names]
    config = _save_choice(config, use)
    return [f"chosen   {', '.join(use) or 'none'} ({CONFIG_NAME})", *sync(config)]


def confirm(config, rule_ids: list[str]) -> list[str]:
    """Record the current fingerprint as ``seen`` in each override of ``rule_ids``."""
    path = config.root / CONFIG_NAME
    text = _read(path)
    lines = []
    for rule_id in rule_ids:
        now = rule_fingerprint(config, rule_id)
        if now is None:
            raise ValueError(f"no rule {rule_id} in the available packs (`pbrain packs show`)")
        rule_line = re.compile(rf"(?m)^[ \t]*rule[ \t]*=[ \t]*([\"']){re.escape(rule_id)}\1.*$")
        for header in list(OVERRIDE_HEADER.finditer(text)):
            stop = re.compile(r"(?m)^[ \t]*\[").search(text, header.end())
            end = stop.start() if stop else len(text)
            body = text[header.end() : end]
            found = rule_line.search(body)
            if not found:
                continue
            entry = f'seen = "{now}"'
            body, count = re.subn(r"(?m)^[ \t]*seen[ \t]*=.*$", entry, body, count=1)
            if not count:
                body = body[: found.end()] + "\n" + entry + body[found.end() :]
            text = text[: header.end()] + body + text[end:]
            break
        else:
            raise ValueError(f'no [[packs.override]] with rule = "{rule_id}" in {CONFIG_NAME}')
        lines.append(f"confirmed {rule_id} (seen = {now})")
    try:
        written = tomllib.loads(text).get("packs", {}).get("override", [])
    except tomllib.TOMLDecodeError:
        written = []
    seen = {str(o.get("rule")): o.get("seen") for o in written if isinstance(o, dict)}
    if any(seen.get(r) != rule_fingerprint(config, r) for r in rule_ids):
        raise ValueError(f"cannot edit {CONFIG_NAME} safely: set `seen` in the override by hand")
    _write(path, text)
    return lines


def listing(config) -> list[str]:
    packs, notes = _resolve(config)
    lines = []
    for pack in packs.values():
        mark = "*" if pack.name in config.packs.use else " "
        load = "always loaded" if pack.always else f"read when {pack.when}"
        source = "+".join([pack.source, *(s for s, _ in pack.additions)])
        lines.append(f"{mark} {pack.name:16} {pack.summary} [{source}; {load}]")
    lines += [f"! {note}" for _, note in notes]
    return [*lines, "* = chosen. `pbrain packs show NAME`, `pbrain packs add NAME...`"]


def _run(args, config) -> int:
    try:
        if args.action == "list":
            lines = listing(config)
        elif args.action == "show":
            packs = available(config)
            if args.name not in packs:
                raise ValueError(f"unknown pack: {args.name}")
            pack = packs[args.name]
            lines = [f"# {pack.title}", "", _render(config, pack, 2)]
            rules = pack_rules(config, pack)
            if rules:
                lines += ["", "Rule ids (fingerprint):"]
                lines += [f"- {pack.name}/{s} {fingerprint(t)}" for s, t in rules.items()]
        elif args.action == "add":
            lines = add(config, args.names)
        elif args.action == "confirm":
            lines = confirm(config, args.rules)
        elif args.action == "remove":
            lines = remove(config, args.names)
        else:
            lines = sync(config, force=args.force, dry_run=args.check) or ["packs up to date"]
            if args.check:
                print("\n".join(lines))
                return 1 if outdated(config) else 0
    except ValueError as error:
        print(f"pbrain packs: {error}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    return 0


def add_parser(subparsers) -> None:
    parser = subparsers.add_parser("packs", help="Shared working rules the project opts into.")
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("list", help="Available packs; * marks the chosen ones.")
    actions.add_parser("show", help="Print one pack.").add_argument("name")
    for name, text in (("add", "Choose packs and write them."), ("remove", "Drop packs.")):
        actions.add_parser(name, help=text).add_argument("names", nargs="+")
    actions.add_parser(
        "confirm", help="Record that overrides were reviewed against the current inherited rules."
    ).add_argument("rules", nargs="+", metavar="PACK/SLUG")
    sync_parser = actions.add_parser("sync", help="Rewrite the chosen packs; review the diff.")
    sync_parser.add_argument("--check", action="store_true", help="Only report; exit 1 if stale.")
    sync_parser.add_argument(
        "--force", action="store_true", help="Replace hand-edited or newer generated text."
    )
    parser.set_defaults(func=_run)
