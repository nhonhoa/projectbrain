"""Small git helpers. Every call is best effort: a failure returns an empty result."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path


def git_env(root: Path) -> dict | None:
    """Environment for git run in ``root``; None means the inherited one.

    Hooks of a linked worktree export ``GIT_DIR`` without ``GIT_WORK_TREE``, and git then takes
    its working directory for the top of the tree, which is wrong for a project in a subfolder.
    ``GIT_DIR`` is dropped when git would find that same directory from ``root`` by itself.
    """
    git_dir = os.environ.get("GIT_DIR")
    if not git_dir or os.environ.get("GIT_WORK_TREE"):
        return None
    root = Path(root).resolve()
    for folder in (root, *root.parents):
        marker = folder / ".git"
        if not marker.exists():
            continue
        try:
            if marker.is_file():  # "gitdir: <path>"
                text = marker.read_text(encoding="utf-8").partition(":")[2].strip()
                marker = folder / text
            if not marker.samefile(git_dir):
                return None
        except OSError:
            return None
        return {name: value for name, value in os.environ.items() if name != "GIT_DIR"}
    return None


def git(root: Path, *args: str, timeout: int = 30) -> str | None:
    """Stdout of a git command, or None when git fails or is missing."""
    try:
        done = subprocess.run(
            ["git", *args],
            capture_output=True,
            cwd=root,
            env=git_env(root),
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


def changed_files(root: Path, staged: bool = False) -> list[str]:
    """Paths under ``root`` (relative to it, forward slashes) that differ from HEAD, untracked
    files included.

    With ``staged`` only the index is considered, which is what a pre-commit hook needs.
    Deleted files are left out. ``root`` may be a subfolder of the git repository.
    """
    # --relative: without it git diff names files from the top of the repository.
    diff = ("--relative", "--name-only", "--diff-filter=ACMRT", "-z")
    if staged:
        out = git(root, "diff", "--cached", *diff)
        return sorted(p for p in (out or "").split("\0") if p)
    names = set()
    out = git(root, "diff", "HEAD", *diff)
    names.update(p for p in (out or "").split("\0") if p)
    out = git(root, "ls-files", "--others", "--exclude-standard", "-z")
    names.update(p for p in (out or "").split("\0") if p)
    return sorted(names)
