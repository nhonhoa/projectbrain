# subagent-model-routing

Skills that pick a model for each subagent by task so subagents do not inherit the most expensive
model of your session. Independent of `pbrain`: neither needs the other; install only when needed.

Layout: edit only `src/` (one source for all agents; see
[skillkit](../../../packages/skillkit/README.md)), then run `skillkit build`. Generated:

- `claude/` — Claude Code plugin (`Agent`, `SendMessage`, `model`: `haiku`/`sonnet`/`opus`/`fable`, `effort`)
- `agy/` — Antigravity (`agy`) skill (`invoke_subagent`, `send_message`, `Model`: `flash_lite`/`flash`/`pro`/`inherit`, `Workspace`)

- `codex/` — Codex skill and its short alias, with routing based on the active spawn tool

## Install for Codex

Run `skillkit install subagent-model-routing --agent codex` in the repository, then start a new
Codex session. Use `$sam` or `$subagent-model-routing` followed by the task. For example:

    $sam Delegate a read-only lookup of the version in plugins/skills/subagent-model-routing/src/skill.toml.

## Install for Claude Code

In Claude Code:

```
/plugin marketplace add nhonhoa/projectbrain
/plugin install subagent-model-routing@projectbrain
```

Or copy `claude/skills/subagent-model-routing/` into `~/.claude/skills/`.

### Keep one copy: install with skillkit

With a clone of this repository, install with [skillkit](../../../packages/skillkit/README.md)
instead of copying: `skillkit install subagent-model-routing` links the Claude Code skill to the
clone and gives `agy` a copy that every `skillkit build` refreshes. Do not also install the plugin,
or Claude Code sees two copies.

### Recommended: make it apply to every spawn

Add to `~/.claude/CLAUDE.md`:

    Before EVERY Agent tool call, apply the `subagent-model-routing` skill and pass `model` and
    `effort` explicitly from its table.

Delegate-first mode: when you invoke the skill by name (`/subagent-model-routing`) or ask to hand
work to subagents, save the main context or run agents in parallel, the main session only
orchestrates and delegates everything that can be split off. It is not on by default; the line above
only asks for explicit `model`/`effort`.

The routing table uses model aliases (`haiku`, `sonnet`, `opus`, `fable`). Prices are dated in the
skill.

## Install for Antigravity (`agy`)

Copy `agy/skills/subagent-model-routing/` into `~/.gemini/config/skills/` (global) or
`.agents/skills/` (project-only):

```powershell
# Windows (PowerShell)
New-Item -ItemType Directory -Force "$HOME\.gemini\config\skills" | Out-Null
Copy-Item -Recurse -Force plugins\skills\subagent-model-routing\agy\skills\subagent-model-routing "$HOME\.gemini\config\skills\"
```

```bash
# macOS / Linux
mkdir -p ~/.gemini/config/skills
cp -r plugins/skills/subagent-model-routing/agy/skills/subagent-model-routing ~/.gemini/config/skills/
```

### Recommended: make it apply to every spawn

Add to `~/.gemini/GEMINI.md` (or your project's `GEMINI.md` / `AGENTS.md`):

    Before EVERY `invoke_subagent` call, apply the `subagent-model-routing` skill and pass `Model`
    explicitly from its routing table.

License: MIT.
