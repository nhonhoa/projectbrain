"""``pbrain map``: a project-level map of which systems use which, and via what.

Declared by hand in ``links.toml`` (at the project root and in each ``extends`` source; the
first definition of a system id wins). Deliberately not per-file detail. Package links from the
consumers scan can be merged in on request. A bad file produces a note, never an exception.
"""

from __future__ import annotations

import json
import sys
import tomllib
from importlib import resources
from pathlib import Path

from . import ecosystem

FILE = "links.toml"
KINDS = ("app", "service", "infra", "package", "external")
MAX_LISTED = 5


def _names(value) -> list[str]:
    items = value if isinstance(value, list) else [value]
    return [str(v).strip() for v in items if isinstance(v, (str, int)) and str(v).strip()]


def _read(file: Path, origin: str) -> tuple[list[dict], list[dict], list[str]]:
    try:
        data = tomllib.loads(file.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        return [], [], [f"{file}: ignored ({error})"]
    systems, links, notes = [], [], []
    for item in data.get("system") or []:
        if not isinstance(item, dict) or not item.get("id"):
            notes.append(f"{file}: a [[system]] without id was skipped")
            continue
        sid = str(item["id"]).strip()
        kind = str(item.get("kind") or "app")
        systems.append(
            {
                "id": sid,
                "name": str(item.get("name") or sid),
                "kind": kind,
                "group": str(item.get("group") or ""),
                "desc": str(item.get("desc") or ""),
                "where": str(item.get("where") or ""),
                "path": str(item.get("path") or ""),
                "source": origin,
                "hide": bool(item.get("hide")),
            }
        )
    for item in data.get("link") or []:
        sources = _names(item.get("from")) if isinstance(item, dict) else []
        targets = _names(item.get("to")) if isinstance(item, dict) else []
        if not sources or not targets:
            notes.append(f"{file}: a [[link]] needs both from and to; skipped")
            continue
        for src in sources:
            for dst in targets:
                links.append(
                    {
                        "from": src,
                        "to": dst,
                        "via": str(item.get("via") or ""),
                        "kind": str(item.get("kind") or "other"),
                    }
                )
    return systems, links, notes


def _files(config) -> list[tuple[Path, str]]:
    found = [(Path(config.root) / FILE, config.project or Path(config.root).name)]
    try:
        for source in ecosystem.sources(config):
            found.append((source["path"] / FILE, source["name"]))
    except Exception:  # noqa: BLE001 - never break the caller
        pass
    return [(file, origin) for file, origin in found if file.is_file()]


def load(config) -> dict:
    """``{"systems", "links", "notes"}`` merged from every links.toml; ``*`` expanded."""
    systems: dict[str, dict] = {}
    raw_links: list[dict] = []
    notes: list[str] = []
    for file, origin in _files(config):
        found, links, problems = _read(file, origin)
        notes += problems
        for system in found:
            systems.setdefault(system["id"], system)
        raw_links += links
    return finish(systems, raw_links, notes)


def finish(systems: dict[str, dict], raw_links: list[dict], notes: list[str]) -> dict:
    def ensure(sid: str) -> None:
        if sid not in systems:
            systems[sid] = {
                "id": sid, "name": sid, "kind": "app", "group": "", "desc": "",
                "where": "", "path": "", "source": "",
            }  # fmt: skip

    for link in raw_links:
        for end in ("from", "to"):
            if link[end] != "*":
                ensure(link[end])
    apps = [s for s, v in systems.items() if v["kind"] == "app"]
    links, seen = [], set()
    for link in raw_links:
        sources = apps if link["from"] == "*" else [link["from"]]
        targets = apps if link["to"] == "*" else [link["to"]]
        for src in sources:
            for dst in targets:
                key = (src, dst, link["via"], link["kind"])
                if src != dst and key not in seen:
                    seen.add(key)
                    links.append({**link, "from": src, "to": dst})
    return _visible({"systems": list(systems.values()), "links": links, "notes": notes})


def _visible(data: dict) -> dict:
    """Drop systems declared with ``hide = true`` and every link touching them."""
    hidden = {s["id"] for s in data["systems"] if s.get("hide")}
    if not hidden:
        return data
    return {
        **data,
        "systems": [s for s in data["systems"] if s["id"] not in hidden],
        "links": [k for k in data["links"] if k["from"] not in hidden and k["to"] not in hidden],
        "hidden": sorted(hidden),
    }


def add_packages(config, data: dict) -> dict:
    """Merge package links of the consumers scan: project -> package (kind ``package``)."""
    from . import consumers

    try:
        projects = consumers.registered_projects()
        sources = consumers.find_sources(projects)
        reports = consumers.scan(sorted(sources), projects, sources, [])
    except Exception as error:  # noqa: BLE001
        return {**data, "notes": [*data["notes"], f"packages: scan failed ({error})"]}
    systems = {s["id"]: s for s in data["systems"]}
    hidden = set(data.get("hidden") or ())
    links = list(data["links"])
    for report in reports:
        pkg = report["package"]
        origin = (report.get("source") or {}).get("project", "")
        if pkg in hidden:
            continue
        existing = systems.get(pkg)
        if existing is not None and not existing.get("source"):  # only named in a link
            existing.update(kind="package", desc=f"source: {origin}" if origin else "")
        if existing is None:
            systems[pkg] = {
                "id": pkg, "name": pkg, "kind": "package", "group": "",
                "desc": f"source: {origin}" if origin else "", "where": "", "path": "",
                "source": "scan",
            }  # fmt: skip
        for consumer in report["consumers"]:
            if consumer["project"] in hidden:
                continue
            inst = consumer.get("installed") or {}
            pins = consumer.get("pins") or []
            version = inst.get("version") or (pins[0]["spec"] if pins else "")
            links.append(
                {
                    "from": consumer["project"],
                    "to": pkg,
                    "via": f"{pkg} {version}".strip(),
                    "kind": "package",
                }
            )
    for link in links:
        for end in ("from", "to"):
            systems.setdefault(
                link[end],
                {
                    "id": link[end], "name": link[end], "kind": "app", "group": "", "desc": "",
                    "where": "", "path": "", "source": "scan",
                },
            )  # fmt: skip
    return {**data, "systems": list(systems.values()), "links": links}


def neighbours(data: dict, system_id: str) -> dict:
    """``{"uses": [(id, via, kind)], "used_by": [(id, via, kind)]}`` of one system."""
    uses = [(k["to"], k["via"], k["kind"]) for k in data["links"] if k["from"] == system_id]
    used_by = [(k["from"], k["via"], k["kind"]) for k in data["links"] if k["to"] == system_id]
    return {"uses": uses, "used_by": used_by}


def find_self(config, data: dict) -> str | None:
    """The id of the current project in the map (project name, folder name or ``path``)."""
    ids = {s["id"] for s in data["systems"]}
    for candidate in (config.project, Path(config.root).name):
        if candidate in ids:
            return candidate
    try:
        here = Path(config.root).resolve()
        for system in data["systems"]:
            if system["path"] and Path(system["path"]).expanduser().resolve() == here:
                return system["id"]
    except OSError:
        pass
    return None


def _brief(items: list[tuple]) -> str:
    shown = [f"{i} ({v})" if v else i for i, v, _ in items[:MAX_LISTED]]
    extra = len(items) - MAX_LISTED
    return ", ".join(shown) + (f" +{extra}" if extra > 0 else "")


def session_line(config) -> str:
    """One line for the session-start context, or ``""``. Never raises; no package scan."""
    try:
        data = load(config)
        sid = find_self(config, data)
        if not sid:
            return ""
        near = neighbours(data, sid)
        parts = []
        if near["uses"]:
            parts.append(f"dùng {_brief(near['uses'])}")
        if near["used_by"]:
            parts.append(f"được dùng bởi {_brief(near['used_by'])}")
        if not parts:
            return ""
        return f"Liên kết hệ thống: {'; '.join(parts)}. Xem: pbrain map {sid}"
    except Exception:  # noqa: BLE001 - hooks fail open
        return ""


def render_html(data: dict, focus: str = "") -> str:
    template = resources.files("pbrain").joinpath("templates", "linkmap.html").read_text("utf-8")
    payload = json.dumps({**data, "focus": focus}, ensure_ascii=False).replace("</", "<\\/")
    return template.replace("__LINKMAP_DATA__", payload.replace(" ", "\\u2028"))


def _format(data: dict, only: str | None) -> list[str]:
    names = {s["id"]: s for s in data["systems"]}
    lines = []
    for sid in [only] if only else sorted(names):
        system = names[sid]
        near = neighbours(data, sid)
        if not only and not (near["uses"] or near["used_by"]):
            continue
        extra = f" - {system['desc']}" if system["desc"] else ""
        lines.append(f"{sid} [{system['kind']}]{extra}")
        for label, key in (("uses", "uses"), ("used by", "used_by")):
            if near[key]:
                items = ", ".join(f"{i} ({v})" if v else i for i, v, _ in near[key])
                lines.append(f"  {label}: {items}")
    return lines


def _command(args, config) -> int:
    data = load(config)
    if args.packages:
        data = add_packages(config, data)
    for note in data["notes"]:
        print(f"pbrain map: {note}", file=sys.stderr)
    only = None
    if args.system:
        only = args.system
        if only not in {s["id"] for s in data["systems"]}:
            print(f"pbrain map: unknown system: {only}", file=sys.stderr)
            return 1
    if args.html:
        data = data if args.packages else add_packages(config, data)
        out = Path(args.html)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render_html(data, only or ""), encoding="utf-8")
        print(f"Wrote {out}")
        return 0
    if args.json:
        if only:
            data = {
                **data,
                "systems": [s for s in data["systems"] if s["id"] == only],
                "links": [k for k in data["links"] if only in (k["from"], k["to"])],
            }
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    lines = _format(data, only)
    print("\n".join(lines) if lines else f"No {FILE} found (project root or extends sources).")
    return 0


def add_parser(subparsers) -> None:
    parser = subparsers.add_parser(
        "map", help="Map of which systems use which, declared in links.toml (+ --html page)."
    )
    parser.add_argument("system", nargs="?", metavar="SYSTEM", help="Show only this system.")
    parser.add_argument("--json", action="store_true", help="Machine-readable output.")
    parser.add_argument(
        "--packages", action="store_true", help="Merge package links of the consumers scan (slow)."
    )
    parser.add_argument("--html", metavar="PATH", help="Write the interactive page to PATH.")
    parser.set_defaults(func=_command)
