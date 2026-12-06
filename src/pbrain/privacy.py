"""``pbrain privacy``: keep private names out of a public repo, its git history included.

A repo is public when its ``pbrain.toml`` says ``[privacy] public = true``. The private terms
are never stored in the public repo itself. They come from:

1. ``~/.pbrain/private-terms.txt``: this machine's list;
2. ``private-terms.txt`` at the root of each ``extends`` repo: the private share. A public repo
   declares that share in ``pbrain.local.toml`` (not committed), so even its name stays out;
3. the folder names of the other projects registered on this machine (``~/.pbrain/projects.json``).

One term per line; ``#`` after a space starts a comment. A plain term matches whole words, any
case, with ``-``, ``_`` and a space interchangeable (``my-app`` also finds ``my_app`` and
``myapp``). ``re:<regex>`` is a Python regular expression. ``term => replacement`` gives the text
that replaces it when the history is rewritten (``pbrain privacy replacements``).

Where it runs: ``pbrain check`` (changed files, so the pre-commit hook refuses the commit), the
commit-msg hook (``pbrain privacy msg``), and ``pbrain privacy scan [--history]`` for a full audit.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

TERMS_FILE = "private-terms.txt"
DEFAULT_REPLACEMENT = "private-name"
MIN_LENGTH = 3
_WORD = "A-Za-z0-9"


@dataclass(frozen=True)
class Term:
    text: str
    source: str
    pattern: re.Pattern
    replacement: str = DEFAULT_REPLACEMENT


@dataclass(frozen=True)
class Hit:
    where: str  # file path, "<path>", "<message>" or "<commit message abc1234>"
    line: int
    term: Term
    text: str


def compile_term(text: str) -> re.Pattern:
    """Whole-word, any-case pattern; ``-``, ``_`` and a space between parts are interchangeable."""
    if text.startswith("re:"):
        return re.compile(text[3:], re.IGNORECASE)
    parts = [re.escape(p) for p in re.split(r"[-_ ]+", text.strip()) if p]
    body = "[-_ ]?".join(parts)
    return re.compile(rf"(?<![{_WORD}]){body}(?![{_WORD}])", re.IGNORECASE)


def mask(text: str) -> str:
    """Show a term without printing it whole (output may end up in logs)."""
    word = text[3:] if text.startswith("re:") else text
    return word if len(word) <= 3 else f"{word[:2]}{'*' * (len(word) - 3)}{word[-1]}"


def parse_terms(text: str, source: str) -> list[Term]:
    terms = []
    for raw in text.splitlines():
        line = re.split(r"(?:^|\s)#", raw, maxsplit=1)[0].strip()  # "#" inside a regex survives
        if not line:
            continue
        replacement = DEFAULT_REPLACEMENT
        if "=>" in line:
            line, replacement = (part.strip() for part in line.split("=>", 1))
        if not line.startswith("re:") and len(line) < MIN_LENGTH:
            continue
        try:
            terms.append(Term(line, source, compile_term(line), replacement or DEFAULT_REPLACEMENT))
        except re.error:
            continue
    return terms


def term_files(config) -> list[Path]:
    """Every terms file that applies to this project, existing or not."""
    from . import ecosystem, registry

    files = [registry.home() / TERMS_FILE]
    try:
        files += [source["path"] / TERMS_FILE for source in ecosystem.sources(config)]
    except Exception:  # noqa: BLE001 - a broken extends entry must not disable the check
        pass
    return files


def load_terms(config) -> list[Term]:
    """The private terms for ``config``, minus the project's own name and ``[privacy] allow``."""
    from . import registry

    terms: list[Term] = []
    for file in term_files(config):
        try:
            terms += parse_terms(file.read_text(encoding="utf-8-sig"), str(file))
        except OSError:
            continue
    own = {Path(config.root).name.lower(), (config.project or "").lower()}
    try:
        for entry in registry.load():
            name = Path(entry["root"]).name
            if len(name) >= MIN_LENGTH and name.lower() not in own:
                terms.append(Term(name, "registered project", compile_term(name)))
    except Exception:  # noqa: BLE001
        pass
    allowed = [a.lower() for a in config.privacy.allow]
    kept, seen = [], set()
    for term in terms:
        key = term.text.lower()
        if key in seen or key in own or any(term.pattern.fullmatch(a) for a in allowed):
            continue
        seen.add(key)
        kept.append(term)
    return kept


def find_hits(text: str, terms: list[Term], where: str) -> list[Hit]:
    hits = []
    for number, line in enumerate(text.splitlines(), 1):
        for term in terms:
            if term.pattern.search(line):
                hits.append(Hit(where, number, term, line.strip()[:200]))
    return hits


def _is_binary(data: bytes) -> bool:
    return b"\0" in data[:8000]


def scan_files(config, paths, terms: list[Term]) -> list[Hit]:
    """Hits in the given files (relative to the root) and in their paths."""
    hits = []
    for rel in paths:
        rel = str(rel).replace("\\", "/")
        hits += find_hits(rel, terms, "<path>")
        path = Path(config.root) / rel
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if not _is_binary(data):
            hits += find_hits(data.decode("utf-8", errors="replace"), terms, rel)
    return hits


def _git(root, *args, input_bytes=None) -> bytes:
    done = subprocess.run(
        ["git", "-C", str(root), *args], input=input_bytes, capture_output=True, timeout=600
    )
    return done.stdout if done.returncode == 0 else b""


def tracked_files(config) -> list[str]:
    out = _git(config.root, "ls-files", "-z")
    return [p for p in out.decode("utf-8", errors="replace").split("\0") if p]


def scan_history(config, terms: list[Term]) -> list[Hit]:
    """Hits in every blob, path, commit message and tag message reachable from any ref."""
    root = config.root
    hits: list[Hit] = []
    blobs: dict[str, str] = {}
    paths: set[str] = set()
    for line in (
        _git(root, "rev-list", "--all", "--objects").decode("utf-8", "replace").splitlines()
    ):
        sha, _, path = line.partition(" ")
        if path:
            paths.add(path)
            blobs.setdefault(sha, path)
    for path in sorted(paths):
        hits += find_hits(path, terms, "<path>")
    if blobs:
        hits += _scan_blobs(root, blobs, terms)
    log = _git(root, "log", "--all", "--format=%h%x00%B%x1e").decode("utf-8", "replace")
    for record in log.split("\x1e"):
        sha, _, body = record.strip().partition("\0")
        if sha:
            hits += find_hits(body, terms, f"<commit message {sha}>")
    tags = _git(root, "for-each-ref", "refs/tags", "--format=%(refname:short)%00%(contents)%1e")
    for record in tags.decode("utf-8", "replace").split("\x1e"):
        name, _, body = record.strip().partition("\0")
        if name:
            hits += find_hits(name + "\n" + body, terms, f"<tag {name}>")
    return hits


def _scan_blobs(root, blobs: dict[str, str], terms: list[Term]) -> list[Hit]:
    """Read every blob once with ``git cat-file --batch``; trees and commits are skipped."""
    request = "".join(f"{sha}\n" for sha in blobs).encode()
    out = _git(root, "cat-file", "--batch", input_bytes=request)
    hits, at = [], 0
    while at < len(out):
        end = out.index(b"\n", at)
        header = out[at:end].decode("ascii", "replace").split()
        at = end + 1
        if len(header) < 3 or header[1] == "missing":
            continue
        size = int(header[2])
        data = out[at : at + size]
        at += size + 1
        if header[1] != "blob" or _is_binary(data):
            continue
        hits += find_hits(
            data.decode("utf-8", "replace"), terms, f"{blobs[header[0]]}@{header[0][:7]}"
        )
    return hits


def replacements(terms: list[Term]) -> str:
    """A ``git filter-repo --replace-text`` file: one ``regex:...==>...`` line per term."""
    lines = []
    for term in terms:
        lines.append(f"regex:(?i){term.pattern.pattern}==>{term.replacement}")
    return "\n".join(lines) + ("\n" if lines else "")


def check_lines(config, paths) -> tuple[list[str], list[str]]:
    """``pbrain check`` step: an error per private term in ``paths``, a warning if none known."""
    if not config.privacy.public:
        return [], []
    terms = load_terms(config)
    if not terms:
        return [], [
            "privacy: public repo but no private terms on this machine "
            f"(~/.pbrain/{TERMS_FILE}, {TERMS_FILE} of a private extends repo, registered projects)"
        ]
    errors = [
        f"privacy: {hit.where}:{hit.line}: names a private term `{mask(hit.term.text)}` "
        f"({hit.term.source}); this repo is public, move it to the private share"
        for hit in scan_files(config, paths, terms)
    ]
    return errors, []


def _print_hits(hits: list[Hit], limit: int) -> None:
    for hit in hits[:limit]:
        print(f"{hit.where}:{hit.line}: `{mask(hit.term.text)}` ({hit.term.source}): {hit.text}")
    if len(hits) > limit:
        print(f"... and {len(hits) - limit} more (use --limit)")


def _command(args, config) -> int:
    terms = load_terms(config)
    if args.privacy_command == "terms":
        for file in term_files(config):
            print(f"{'found  ' if file.is_file() else 'missing'}  {file}")
        print(f"{len(terms)} term(s):")
        for term in terms:
            print(f"  {mask(term.text):24} {term.source}")
        return 0
    if args.privacy_command == "replacements":
        text = replacements(terms)
        if args.out:
            Path(args.out).write_text(text, encoding="utf-8")
            print(f"wrote {len(terms)} rule(s) to {args.out} (git filter-repo --replace-text)")
        else:
            print(text, end="")
        return 0
    if not terms:
        print(
            f"no private terms known: write ~/.pbrain/{TERMS_FILE} "
            f"or add {TERMS_FILE} to a private share"
        )
        return (
            0 if args.privacy_command == "msg" else 1
        )  # a commit is not blocked for lack of a list
    if args.privacy_command == "msg":
        text = Path(args.file).read_text(encoding="utf-8", errors="replace")
        body = "\n".join(line for line in text.splitlines() if not line.startswith("#"))
        hits = find_hits(body, terms, "<message>")
    elif args.history:
        hits = scan_history(config, terms)
    else:
        hits = scan_files(config, args.files or tracked_files(config), terms)
    _print_hits(hits, args.limit if hasattr(args, "limit") else 50)
    what = (
        "commit message"
        if args.privacy_command == "msg"
        else ("history" if args.history else "files")
    )
    if hits or args.privacy_command != "msg":
        print(f"-- pbrain privacy: {len(hits)} hit(s) in {what}, {len(terms)} term(s)")
    return 1 if hits else 0


def add_parser(subparsers) -> None:
    parser = subparsers.add_parser(
        "privacy", help="Find private names in a public repo (files, commit messages, history)."
    )
    commands = parser.add_subparsers(dest="privacy_command", required=True)
    scan = commands.add_parser("scan", help="Scan tracked files (or FILES), or the whole history.")
    scan.add_argument("files", nargs="*", help="Files to scan (default: every tracked file).")
    scan.add_argument("--history", action="store_true", help="Every blob, path and message in git.")
    scan.add_argument("--limit", type=int, default=50, help="Hits to print (default 50).")
    scan.set_defaults(func=_command, history=False)
    msg = commands.add_parser("msg", help="Check a commit message file (commit-msg hook).")
    msg.add_argument("file")
    msg.set_defaults(func=_command, history=False, files=[], limit=50)
    terms = commands.add_parser("terms", help="Where the private terms come from, and how many.")
    terms.set_defaults(func=_command, history=False)
    repl = commands.add_parser(
        "replacements", help="Write a git filter-repo --replace-text file to scrub the history."
    )
    repl.add_argument("--out", help="File to write (default: print).")
    repl.set_defaults(func=_command, history=False)
