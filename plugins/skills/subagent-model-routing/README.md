# subagent-model-routing

Skills that pick a model for each subagent by task so subagents do not inherit the most expensive
model of your session. Independent of `pbrain`: neither needs the other; install only when needed.

Layout:

- `claude/` — Claude Code plugin (`Agent`, `SendMessage`, `model`: `haiku`/`sonnet`/`opus`/`fable`, `effort`)
- `agy/` — Antigravity (`agy`) skill (`invoke_subagent`, `send_message`, `Model`: `flash_lite`/`flash`/`pro`/`inherit`, `Workspace`)

## Install for Claude Code

In Claude Code:

```
/plugin marketplace add nhonhoa/projectbrain
/plugin install subagent-model-routing@projectbrain
```

Or copy `claude/skills/subagent-model-routing/` into `~/.claude/skills/`.

### Keep one copy: link instead of copying

If you keep a clone of this repository, link the installed skill to it so an edit or `git pull`
reaches every agent at once and no stale copy is left behind:

```powershell
# Windows (PowerShell), from the repository root; the target must be on a local drive
New-Item -ItemType Junction -Path "$HOME\.claude\skills\subagent-model-routing" -Target "$PWD\plugins\skills\subagent-model-routing\claude\skills\subagent-model-routing"
New-Item -ItemType Junction -Path "$HOME\.gemini\config\skills\subagent-model-routing" -Target "$PWD\plugins\skills\subagent-model-routing\agy\skills\subagent-model-routing"
```

```bash
# macOS / Linux, from the repository root
ln -s "$PWD/plugins/skills/subagent-model-routing/claude/skills/subagent-model-routing" ~/.claude/skills/
ln -s "$PWD/plugins/skills/subagent-model-routing/agy/skills/subagent-model-routing" ~/.gemini/config/skills/
```

Remove an existing copied folder first. Do not also install the plugin, or Claude Code sees two
copies.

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
