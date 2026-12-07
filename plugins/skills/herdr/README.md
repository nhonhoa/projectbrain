# herdr

A skill for coding agents that run in [herdr](https://github.com/herdrdev/herdr) panes and need to
ask an agent in another pane or workspace for work: "ask the agent in the api workspace where the
SSO config lives", "have the sibling pane update its endpoint". Works without `pbrain`; `pbrain
setup` installs it on a machine where herdr is present. Needs [herdr](https://github.com/herdrdev/herdr):
without it the skill tells the agent to ask you about installing herdr. The source supports Claude Code, Antigravity (`agy`) and Codex.
The skill text is in Vietnamese; the script and its messages are in English.

What it does (`scripts/herdr-comm.ps1`, Windows PowerShell 5.1 or PowerShell 7+):

- picks the target from live `herdr agent list` data (kind, status, cwd), never a pane that is
  `working`/`blocked`, never its own pane; waits for an idle one instead of interrupting;
- clears the target's context (`/clear`) on first contact, sends a self-contained prompt with a
  unique reply marker, and collects the reply from the pane;
- **sets the model and effort of a Claude or `agy` peer per task** (`-Model haiku|sonnet|opus|fable`
  for Claude, `flash_lite|flash|pro` or `neon|carbon|hydrogen` for `agy`, with cross-mapping;
  `-Effort low|medium|high|xhigh|max`; default `sonnet`/`medium` for Claude and `flash`/`medium`
  (`gemini-4-carbon-medium`) for `agy` on a fresh context, unchanged on a follow-up), following
  the routing table of [`subagent-model-routing`](../subagent-model-routing/README.md). Both Claude
  Code and `agy` save `/model` and `/effort` choices as the global default in their `settings.json`
  (`~/.claude/settings.json` / `~/.gemini/antigravity-cli/settings.json`); the script snapshots that
  file and restores it, and the peer keeps the switched model.

Layout:

- `src/` — the only source; edit here, then run `skillkit build`
  ([skillkit](../../../packages/skillkit/README.md))
- `claude/` — generated Claude Code plugin; the skill is `claude/skills/herdr/`
- `agy/` — generated `agy` skill, `agy/skills/herdr/`
- `codex/` — generated Codex skill, `codex/skills/herdr/`

## Install for Codex

Run `skillkit install herdr --agent codex`. In a new Codex session inside Herdr, invoke
`$herdr` with the target workspace or pane and the task. Use `-AgentKind codex` to request
a Codex peer. First contact uses `/new`; `-PaneId ... -NoClear` continues the conversation.
Codex peers keep their active model and reasoning effort. The script passes the request as a
temporary UTF-8 file on the shared local machine and collects the reply from the pane.

## Install for Claude Code

```
/plugin marketplace add nhonhoa/projectbrain
/plugin install herdr@projectbrain
```

Or copy `claude/skills/herdr/` into `~/.claude/skills/`.

## Install for Antigravity (`agy`)

Copy `agy/skills/herdr` into `~/.gemini/config/skills/` (global) or `.agents/skills/` (project-only):

```powershell
New-Item -ItemType Directory -Force "$HOME\.gemini\config\skills" | Out-Null
Copy-Item -Recurse -Force plugins\skills\herdr\agy\skills\herdr "$HOME\.gemini\config\skills\"
```

An `agy` caller can choose the model of a Claude or `agy` peer the same way.

With a clone of this repository, `skillkit install herdr` does both installs and keeps them in step
with the source. When herdr is not on PATH it says where to get it and asks whether to install the
skill anyway (`--yes`: do not ask).

With pbrain: `pbrain setup` copies the skill for Claude Code, `agy` and Codex when herdr is installed.

## Recommended

Install `subagent-model-routing` too: the herdr skill points to its routing table to choose a
peer's model instead of copying it.

License: MIT.
