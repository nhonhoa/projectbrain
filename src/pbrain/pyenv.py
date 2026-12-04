"""Find the Python a project runs under, so commands that import its code can use it.

`pbrain` is often installed machine-wide (`uv tool install`) in its own interpreter, which cannot
import the project's dependencies. Order, as in the hook runner (templates/pbrain_run.py, which
stays standalone): the interpreter named by PBRAIN_PYTHON, then the project's venv, venv/.venv/env.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

VENV_FOLDERS = ("venv", ".venv", "env")
VENV_PYTHONS = ("Scripts/python.exe", "bin/python")
REEXEC_COMMANDS = {"check", "cases"}  # the commands that import the project's code
GUARD_ENV = "PBRAIN_REEXEC"  # set on the child; PBRAIN_NO_REEXEC=1 opts out


def project_pythons(root: Path) -> list[Path]:
    """Existing interpreters to prefer for the project, best first."""
    found = []
    override = os.environ.get("PBRAIN_PYTHON")
    if override:
        found.append(Path(override))
    for folder in VENV_FOLDERS:
        found.extend(root / folder / tail for tail in VENV_PYTHONS)
    return [python for python in found if python.is_file()]


def is_running(python: Path) -> bool:
    """Whether ``python`` is the interpreter running now (same environment, same executable)."""
    try:
        prefix = Path(sys.prefix).resolve()
        resolved = python.resolve()
        if resolved == Path(sys.executable).resolve() or prefix in resolved.parents:
            return True
        return python.parent.parent.resolve() == prefix  # venv launcher outside the prefix
    except OSError:
        return False


def has_pbrain(python: Path) -> bool:
    try:
        probe = subprocess.run(
            [str(python), "-c", "import pbrain"], capture_output=True, timeout=30
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return probe.returncode == 0


def reexec(command: str, root: Path, argv: list[str]) -> int | None:
    """Run the command again under the project's Python; the exit code, or None to stay here."""
    if (
        command not in REEXEC_COMMANDS
        or os.environ.get(GUARD_ENV)
        or os.environ.get("PBRAIN_NO_REEXEC")
    ):
        return None
    for python in project_pythons(root):
        if is_running(python):
            return None
        if has_pbrain(python):
            env = {**os.environ, GUARD_ENV: "1"}
            return subprocess.run([str(python), "-m", "pbrain", *argv], env=env).returncode
    return None
