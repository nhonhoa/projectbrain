# Agent instructions

The rules of this repository are in `CLAUDE.md`: read it first.

If you are a coding agent that a skill under `plugins/skills/` does not support yet, run
`skillkit status` (or `PYTHONPATH=packages/skillkit python -m skillkit status`) and offer the user
to port it with `skillkit port <skill> --agent <you>`.
