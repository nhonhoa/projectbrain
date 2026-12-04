"""The newest released pbrain this machine knows of, and the hint to upgrade a behind project.

``~/.pbrain/latest.json``: ``{"version", "source", "checked"}``. Sources (no network): the
highest version seen running from a non-editable install, and the highest strict ``vX.Y.Z`` tag
of a registered project whose root ``pyproject.toml`` names the package ``pbrain``.
Every function here fails open: an error means "nothing known", never an exception.
"""

from __future__ import annotations

import json
import re
import sys
import time
import tomllib
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, registry

FILE_NAME = "latest.json"
TTL = 3600
_TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
_GIT_URL = re.compile(r"git\+[^\s\"',;#]+")


def parse(version: str) -> tuple[int, ...] | None:
    found = re.match(r"^(\d+)\.(\d+)\.(\d+)", str(version or "").strip())
    return tuple(int(p) for p in found.groups()) if found else None


def _state_path() -> Path:
    return registry.home() / FILE_NAME


def _read() -> dict:
    try:
        data = json.loads(_state_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(version: str, source: str) -> None:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        _state_path().parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps({"version": version, "source": source, "checked": now})
        _state_path().write_text(text, encoding="utf-8")
    except OSError:
        pass


def _direct_url() -> dict:
    """``direct_url.json`` of the running pbrain distribution (``{}`` when absent)."""
    try:
        from importlib import metadata

        raw = metadata.distribution("pbrain").read_text("direct_url.json")
        data = json.loads(raw) if raw else {}
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def is_editable() -> bool:
    return bool((_direct_url().get("dir_info") or {}).get("editable"))


def note_running() -> None:
    """Record the running version when it is released (non-editable) and higher. Never raises."""
    try:
        mine = parse(__version__)
        if not mine or is_editable():
            return
        known = parse(_read().get("version", ""))
        if known is None or mine > known:
            _write(__version__, "running")
    except Exception:  # noqa: BLE001
        pass


def _is_pbrain_root(root: Path) -> bool:
    try:
        data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return False
    return data.get("project", {}).get("name") == "pbrain"


def _tag_versions() -> list[tuple[int, ...]]:
    from .gitutil import git

    found = []
    for entry in registry.load():
        root = Path(entry.get("root", ""))
        if not root.is_dir() or not _is_pbrain_root(root):
            continue
        for tag in (git(root, "tag", "--list", "v*") or "").split():
            match = _TAG.match(tag.strip())
            if match:
                found.append(tuple(int(p) for p in match.groups()))
    return found


def latest_known() -> str | None:
    """Highest released version known here; recomputed at most once an hour. Never raises."""
    cached = None
    try:
        state = _read()
        cached = state.get("version") or None
        try:
            age = time.time() - datetime.fromisoformat(state.get("checked", "")).timestamp()
        except ValueError:
            age = TTL
        if cached and 0 <= age < TTL:
            return cached
        best = parse(cached) if cached else None
        source = state.get("source", "running")
        tags = _tag_versions()
        if tags and (best is None or max(tags) > best):
            best, source = max(tags), "tag"
        if best is None:
            return None
        version = ".".join(map(str, best))
        _write(version, source)
        return version
    except Exception:  # noqa: BLE001
        return cached


def _git_pin(config) -> tuple[str, str] | None:
    """``(file, git url)`` of the project's pbrain pin when it is a git pin, else the file only."""
    from . import consumers

    pins = [
        p
        for p in consumers.collect_pins(config.root, consumers.project_files(config.root))
        if p.get("package") == "pbrain"
    ]
    if not pins:
        return None
    pin = pins[0]
    url = ""
    try:
        lines = (config.root / pin["file"]).read_text(encoding="utf-8-sig").splitlines()
        found = _GIT_URL.search(lines[pin["line"] - 1]) if pin.get("line") else None
        url = found.group(0) if found else ""
    except (OSError, IndexError, KeyError):
        pass
    return pin["file"], url


def upgrade_hint(config) -> str:
    """One line (Vietnamese) telling a behind project how to upgrade; ``""`` when not needed."""
    try:
        latest = latest_known()
        mine, newest = parse(__version__), parse(latest or "")
        if not newest or not mine or mine >= newest or is_editable():
            return ""
        pin = _git_pin(config)
        url = pin[1] if pin else ""
        if url:
            base = url.rsplit("@", 1)[0] if "@" in url.split("://", 1)[-1] else url
        else:
            base = (_direct_url().get("url") or "") if _direct_url().get("vcs_info") else ""
            base = f"git+{base}" if base and not base.startswith("git+") else base
        head = f"pbrain của dự án đang là {__version__}, máy đã có bản {latest}. Nâng: "
        if base:
            target = f"{base}@v{latest}"
            command = f'{sys.executable} -m pip install -U "pbrain @ {target}"'
            if pin:
                step = f"đổi dòng ghim trong {pin[0]} thành @v{latest} rồi chạy {command}"
                return f"{head}{step}; xong commit file ghim."
            return f"{head}không có dòng ghim, chạy {command}."
        return f"{head}nâng pbrain lên {latest} (pip install -U trong cùng môi trường)."
    except Exception:  # noqa: BLE001 - hooks fail open
        return ""
