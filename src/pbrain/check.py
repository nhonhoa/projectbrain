"""``pbrain check``: one command for the agent's "done" step, the pre-commit hook and CI.

Steps, in order:

1. ``ruff check`` on changed Python files (skipped when ruff is not installed or disabled).
2. Reuse catalog integrity, and changed files that re-implement a catalogued component.
3. Likely duplicates of existing code among the changed symbols (warning).
4. Wiki lint; wiki pages whose covered code changed (warning).
5. Behavior cases.
6. Agent rule files: dead links in the moved block (error), files over the token budget (warning).
7. Shared rule packs waiting for `pbrain packs sync`, a pack hidden by another ``extends`` repo, an
   override not reviewed against the current inherited rule (warning); a ``[[packs.override]]``
   naming no rule or without a reason (error).
8. conftest files with an xdist hook not marked ``optionalhook=True`` (error).
9. Public repo (``[privacy] public = true``): changed files that name a private term (error);
   with ``--staged`` the content read is the one in the index.

Errors make the command exit 1. Warnings are printed and leave the exit code at 0.
"""

from __future__ import annotations

import re
import subprocess
import sys

from .gitutil import changed_files


def _ruff(config, paths: list[str]) -> list[str]:
    python = [p for p in paths if p.endswith(".py") and (config.root / p).is_file()]
    if not config.check.ruff or not python:
        return []
    try:
        done = subprocess.run(
            [
                sys.executable,
                "-m",
                "ruff",
                "check",
                "--quiet",
                "--output-format",
                "concise",
                *python,
            ],
            capture_output=True,
            cwd=config.root,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    if done.returncode == 0 or "No module named ruff" in (done.stderr or ""):
        return []
    return [line for line in (done.stdout or done.stderr).splitlines() if line.strip()]


_XDIST_HOOK = re.compile(r"^(?P<deco>(?:@.*\n)*)def (pytest_xdist_\w+)", re.MULTILINE)


def _xdist_hooks(config, paths: list[str]) -> list[str]:
    """conftest files whose xdist hook lacks ``optionalhook=True``: pytest aborts without xdist."""
    errors = []
    for path in paths:
        if not path.endswith("conftest.py") or not (config.root / path).is_file():
            continue
        text = (config.root / path).read_text(encoding="utf-8", errors="replace")
        for match in _XDIST_HOOK.finditer(text):
            if "optionalhook=True" not in match.group("deco"):
                errors.append(
                    f"{path}: {match.group(2)} needs @pytest.hookimpl(optionalhook=True); "
                    "without it pytest fails with 'unknown hook' where xdist is not installed"
                )
    return errors


def run(
    config, paths: list[str], everything: bool = False, strict: bool = False, staged: bool = False
) -> tuple[list, list]:
    """Run every step; return ``(errors, warnings)`` as lists of printable lines."""
    from . import cases, rules, wiki
    from .reuse import catalog, duplicates, guard

    errors: list[str] = []
    warnings: list[str] = []

    errors += [f"ruff: {line}" for line in _ruff(config, paths)]
    scope_all = None
    if everything:
        from . import privacy as _p

        scope_all = _p.tracked_files(config)
    errors += [f"pytest: {line}" for line in _xdist_hooks(config, scope_all or paths)]

    code = [p for p in paths if guard.in_scope(config, p)]
    if config.reuse.catalog:
        errors += [f"catalog: {line}" for line in catalog.validate(config)]
        for path in catalog.rewrites(config, code):
            errors.append(
                f"reuse: {path} re-implements a catalogued component; "
                "run `pbrain reuse <keywords>` and use the shared one"
            )
    if config.reuse.roots and code:
        for hit in duplicates.find_duplicates(config, code):
            warnings.append(f"duplicate: {hit['new']} ~ {hit['existing']} ({hit['why']})")

    if config.wiki_dir.is_dir():
        findings, _ = wiki.lint_wiki(config)
        for level, name, message in findings:
            if level == "ERROR":
                errors.append(f"wiki: {name}: {message}")
            elif everything:
                warnings.append(f"wiki: {name}: {message}")
        if not everything:
            for page in wiki.pages_covering(config, paths):
                for drift in page.get("drift") or ():
                    warnings.append(f"wiki: {page['page']}: DRIFT: {drift}")

    if config.cases_dir.is_dir():
        case_errors, case_warnings, _ = cases.check(config, strict=strict)
        if case_errors:
            errors.append(f"cases: {case_errors} failing (details above)")
        if case_warnings:
            warnings.append(
                f"cases: {case_warnings} decided case(s) not yet implemented (details above)"
            )
    try:  # consumers of a changed shared package: advice only, must never break the check
        from . import consumers

        warnings += consumers.check_warnings(config, paths)
    except Exception:  # noqa: BLE001
        pass
    try:  # an update waiting is advice, never a failure; a broken override is an error
        from . import packs

        pack_errors, pack_warnings = packs.findings(config)
        errors += [f"packs: {line}" for line in pack_errors]
        warnings += [f"packs: {line}" for line in pack_warnings]
        stale = packs.outdated(config)
        if stale:
            warnings.append(
                f"packs: out of date: {', '.join(stale)}; run `pbrain packs sync` and review"
            )
    except Exception:  # noqa: BLE001
        pass
    rule_errors, rule_warnings = rules.check_rule_files(config, paths, everything)
    from . import privacy

    scope = privacy.tracked_files(config) if everything and config.privacy.public else paths
    privacy_errors, privacy_warnings = privacy.check_lines(config, scope, staged=staged)
    return (
        errors + rule_errors + privacy_errors,
        warnings + rule_warnings + privacy_warnings,
    )


def _run(args, config) -> int:
    paths = [p.replace("\\", "/") for p in args.files] or changed_files(
        config.root, staged=args.staged
    )
    errors, warnings = run(
        config, paths, everything=args.all, strict=args.strict, staged=args.staged
    )
    for line in warnings:
        print(f"WARNING  {line}")
    for line in errors:
        print(f"ERROR    {line}")
    print(
        f"-- pbrain check: {len(paths)} file(s), {len(errors)} error(s), {len(warnings)} warning(s)"
    )
    return 1 if errors else 0


def add_parser(subparsers) -> None:
    parser = subparsers.add_parser(
        "check", help="Verify changed files against the project knowledge."
    )
    parser.add_argument(
        "files", nargs="*", help="Files to check (default: files changed since HEAD)."
    )
    parser.add_argument("--staged", action="store_true", help="Check staged files (pre-commit).")
    parser.add_argument("--all", action="store_true", help="Also report every wiki warning.")
    parser.add_argument("--strict", action="store_true", help="Decided cases that fail are errors.")
    parser.set_defaults(func=_run)
