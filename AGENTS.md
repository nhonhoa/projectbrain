# Agent instructions

Read [CLAUDE.md](CLAUDE.md) first for repository rules and the wiki workflow. Read
Vietnamese wiki pages as UTF-8. In PowerShell, use `Get-Content -Raw -Encoding UTF8 <path>`.

Use the repository virtualenv. In a linked worktree that shares the main
checkout's virtualenv, set `$python` to that environment's interpreter and
resolve the source directories from the worktree root. From the root in PowerShell:

```powershell
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
$source = (Resolve-Path .\src).Path
$skillkit = (Resolve-Path .\packages\skillkit).Path
$env:PYTHONPATH = "$source;$skillkit"
& $python -m pbrain check
& $python -m pytest -q
& $python -m ruff check .
```

Test tiers (rules: `docs/agent-rules/test-speed.md`; needs `pip install "pytest-xdist[psutil]"`; times
measured on a 64-core machine, sequential run was 26 min 28 s). `-n auto` takes physical cores x free CPU,
capped by `PYTEST_MAX_WORKERS` (default 8); the slow tests are the git-heavy resync and check tests.

- Inner loop: one file, `& $python -m pytest -q tests/test_x.py`.
- Before commit: `& $python -m pytest -q -n auto -m "not slow"` (527 tests, about 3 min).
- Before merge or push: `& $python -m pytest -q -n auto --dist worksteal` (539 tests, about 6 min).

Use `& $python -m pbrain ...` for the other pbrain commands in CLAUDE.md.
Packages under `packages/` have their own test settings. For skillkit, from the root:

```powershell
& $python -m skillkit check
Push-Location packages\skillkit
try { & $python -m pytest -q } finally { Pop-Location }
```

If a skill in `plugins/skills/` has no build for your agent, run
`& $python -m skillkit status` and offer
`skillkit port <skill> --agent <agent>`.
