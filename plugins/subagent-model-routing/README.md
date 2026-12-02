# subagent-model-routing

A Claude Code skill that picks a model and effort for each subagent by task, so subagents do not
inherit the most expensive model of your session.

## Install

In Claude Code:

    /plugin marketplace add nhonhoa/projectbrain
    /plugin install subagent-model-routing@projectbrain

Or copy `skills/subagent-model-routing/` into `~/.claude/skills/`.

## Recommended: make it apply to every spawn

Add to `~/.claude/CLAUDE.md`:

    Before EVERY Agent tool call, apply the `subagent-model-routing` skill and pass `model` and
    `effort` explicitly from its table.

The routing table uses model aliases (`haiku`, `sonnet`, `opus`, `fable`). Prices are dated in the
skill. License: MIT.

## Antigravity (`agy`)

An adapted `agy` version (using `invoke_subagent`, `Model`: `flash_lite`/`flash`/`pro`/`inherit`,
`Workspace`, and `send_message`) lives in
`plugins/subagent-model-routing/agy/skills/subagent-model-routing/SKILL.md` (and is mirrored to
`.agents/skills/subagent-model-routing/SKILL.md` for this workspace).

Running `pbrain setup` on a machine with Antigravity (`~/.gemini` or `agy` on `PATH`) automatically
installs it globally to `~/.gemini/config/skills/subagent-model-routing/SKILL.md`, or you can copy
`agy/skills/subagent-model-routing/` there manually.
