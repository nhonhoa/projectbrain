"""Guess the language a project's prose documents are written in, from characteristic letters.

Used once, when `pbrain init` creates pbrain.toml, to pre-fill `[wiki] lang`. Dependency-free and
bounded: at most MAX_FILES documents, MAX_BYTES read from each. Only a clear winner is reported;
English is the default of the wiki, so it is never written.

Agent rule files (CLAUDE.md, AGENTS.md, GEMINI.md) are not counted: they are often English
boilerplate in front of a project's own language, which is the very ambiguity this resolves.
"""

from __future__ import annotations

import os
from pathlib import Path

from . import pyenv

# code -> (letters that mark the language, share of all letters that makes a document "of" it).
# Vietnamese: the letters below plus the stacked tone-mark block U+1EA0-U+1EF9 (ạ ấ ầ ... ỹ); in
# running prose these are ~15-25% of letters, in English/French/code comments ~0%.
VIETNAMESE = "ăĂđĐơƠưƯ" + "".join(chr(code) for code in range(0x1EA0, 0x1EFA))
LANGUAGES = {"vi": (VIETNAMESE, 0.04)}

EXTENSIONS = {".md", ".rst", ".txt"}
RULE_FILES = {"claude.md", "agents.md", "gemini.md"}
SKIP_DIRS = {
    "node_modules",
    "site-packages",
    "dist",
    "build",
    "__pycache__",
    "vendor",
    "vendors",
    "third_party",
    *pyenv.VENV_FOLDERS,
}
MAX_FILES = 50
MAX_BYTES = 20_000
MIN_LETTERS = 200  # a document shorter than this says nothing
MIN_DOCUMENTS = 2  # the winner needs this many documents ...
MIN_SHARE = 0.6  # ... and this share of the documents that have enough text


def _documents(root: Path, skip: Path | None) -> list[Path]:
    found: list[Path] = []
    for folder, dirs, files in os.walk(root):
        here = Path(folder)
        dirs[:] = sorted(
            d
            for d in dirs
            if not d.startswith(".") and d not in SKIP_DIRS and (skip is None or here / d != skip)
        )
        for name in sorted(files):
            path = here / name
            if path.suffix.lower() in EXTENSIONS and name.lower() not in RULE_FILES:
                found.append(path)
                if len(found) >= MAX_FILES:
                    return found
    return found


def classify(text: str) -> str:
    """The language code a text is written in, or '' when none of the known ones, or too short."""
    letters = sum(1 for char in text if char.isalpha())
    if letters < MIN_LETTERS:
        return ""
    best, best_share = "", 0.0
    for code, (marks, threshold) in LANGUAGES.items():
        share = sum(1 for char in text if char in marks) / letters
        if share >= threshold and share > best_share:
            best, best_share = code, share
    return best


def detect_language(root: Path, wiki_dir: Path | None = None) -> tuple[str, int]:
    """``(code, documents)`` of the dominant language of the project's prose, or ``("", 0)``."""
    votes: dict[str, int] = {}
    readable = 0
    for path in _documents(root, wiki_dir):
        try:
            with path.open(encoding="utf-8", errors="ignore") as handle:
                text = handle.read(MAX_BYTES)
        except OSError:
            continue
        if sum(1 for char in text if char.isalpha()) < MIN_LETTERS:
            continue
        readable += 1
        code = classify(text)
        if code:
            votes[code] = votes.get(code, 0) + 1
    if not votes:
        return "", 0
    code = max(votes, key=votes.__getitem__)
    if votes[code] >= MIN_DOCUMENTS and votes[code] / readable >= MIN_SHARE:
        return code, votes[code]
    return "", 0
