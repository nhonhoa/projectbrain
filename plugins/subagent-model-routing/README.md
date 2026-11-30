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
