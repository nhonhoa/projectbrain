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
